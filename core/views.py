import json
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import ai, push
from .forms import (AccountForm, CommentForm, PetForm, PetScanForm, PlantForm, PlantScanForm, PostForm, SaveIdentifiedPetForm, TaskForm, VaccineForm)
from .image_utils import prepare_photo
from .models import (PET_KINDS, PLANT_KINDS, CareTask, Comment, Pet, Plant, PushSubscription, Scan, Toxicity, Vote, Post)


# ---------- home / login ----------
def login_page(request):
    if request.user.is_authenticated:
        return redirect("home")
    return render(request, "login.html")


@login_required
def home(request):
    today = timezone.localdate()
    base = CareTask.objects.filter(owner=request.user, active=True).select_related("plant", "pet")
    due = base.filter(next_due__lte=today)
    soon = base.filter(next_due__gt=today, next_due__lte=today + timedelta(days=7))
    return render(request, "home.html", {
        "due": due, "soon": soon,
        "plant_count": Plant.objects.filter(owner=request.user).count(),
        "pet_count": Pet.objects.filter(owner=request.user).count(),
    })


# ---------- plants ----------
def _matches_latin(species, latin):
    """True if `species` is the Latin name or genus `latin` (e.g. "Lilium" matches "Lilium candidum")."""
    species, latin = species.casefold().split(), latin.casefold().split()
    return bool(latin) and species[:len(latin)] == latin


def toxic_alerts(plant, pets):
    species = plant.species.strip()
    common = plant.common_name.strip().casefold()
    if not (species or common) or not pets:
        return []
    out = []
    for t in Toxicity.objects.filter(pet_species__in={p.species for p in pets}):
        # Whole-name matching only: a substring check would flag a "peace lily" as a true lily (Lilium).
        if _matches_latin(species, t.plant_name) or (common and t.common_name.casefold() == common):
            out += [(p, t) for p in pets if p.species == t.pet_species]
    return out


def toxic_plants_for(pet, plants):
    """The other direction: which of the user's plants are toxic for this pet -> [(plant, toxicity)]."""
    return [(plant, tox) for plant in plants for _, tox in toxic_alerts(plant, [pet])]


def _warn_toxic_plants(request, pet):
    found = toxic_plants_for(pet, list(request.user.plants.all()))
    if found:
        names = ", ".join(sorted({str(plant) for plant, _ in found}))
        messages.warning(request, f"⚠️ Warning: some of your plants are toxic to {pet.name}: {names}.")


def _save_pet_photo(request, pet):
    if "photo" in request.FILES:  # a new photo was chosen; otherwise keep the current one
        photo_name, photo_content = prepare_photo(request.FILES["photo"])
        pet.photo.save(photo_name, photo_content, save=False)


@login_required
def plant_list(request):
    return render(request, "plants/list.html", {"plants": Plant.objects.filter(owner=request.user)})


def _camera(request, mode, error=""):
    """Full-screen camera page used for both plant scans and pet identification."""
    last = Scan.objects.filter(owner=request.user).exclude(image="").first()
    return render(request, "camera.html", {
        "mode": mode,
        "error": error,
        "last_photo": last.image.url if last else "",
    }, status=400 if error else 200)


def _camera_done(request, url):
    # The camera page submits with fetch(): answer with JSON so that flash messages
    # (e.g. the toxicity warning) survive until the browser opens the result page.
    if request.headers.get("X-Camera"):
        return JsonResponse({"url": url})
    return redirect(url)


def _camera_error(request, mode, form):
    error = "Could not read this photo. Try a JPG, PNG or WebP image."
    if "photo" not in form.errors:
        error = "Please check the details and try again."
    if request.headers.get("X-Camera"):
        return JsonResponse({"error": error}, status=400)
    return _camera(request, mode, error)


@login_required
def plant_scan(request):
    if request.method != "POST":
        return _camera(request, "plant")
    form = PlantScanForm(request.POST, request.FILES)
    if not form.is_valid():
        return _camera_error(request, "plant", form)
    plant = form.save(commit=False)
    plant.owner = request.user
    photo_name, photo_content = prepare_photo(form.cleaned_data["photo"])
    plant.photo.save(photo_name, photo_content, save=False)
    plant.save()
    cands = ai.identify(plant.photo.path, "plant")
    top = cands[0] if cands else {}
    plant.species = top.get("species", "")
    plant.common_name = top.get("common_name", "")
    if not plant.name:
        plant.name = plant.common_name or plant.species or "New plant"
    plant.save()
    rep = ai.diagnose_plant(plant.photo.path, plant.species, plant.common_name)
    Scan.objects.create(
        owner=request.user, kind="plant", image=plant.photo.name, plant=plant,
        species=plant.species, common_name=plant.common_name, score=top.get("score", 0),
        candidates=cands, health=rep["health"], diagnosis=rep["diagnosis"],
        advice=rep["advice"], confidence=rep["confidence"], variety=rep.get("variety", ""),
    )
    today = timezone.localdate()
    for kind, title, days in (("udat", "Watering", 7), ("fertilizat", "Fertilizing", 30)):
        CareTask.objects.create(
            owner=request.user, plant=plant, kind=kind, title=title,
            frequency_days=days, next_due=today + timedelta(days=days),
        )
    if toxic_alerts(plant, list(request.user.pets.all())):
        messages.warning(request, "⚠️ Warning: this plant is toxic to one of your pets!")
    return _camera_done(request, plant.get_absolute_url())


@login_required
def plant_new(request):
    form = PlantForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        plant = form.save(commit=False)
        plant.owner = request.user
        photo = form.cleaned_data["photo"]
        if photo:
            photo_name, photo_content = prepare_photo(photo)
            plant.photo.save(photo_name, photo_content, save=False)
        plant.save()
        today = timezone.localdate()
        CareTask.objects.create(
            owner=request.user,
            plant=plant,
            kind="udat",
            title="Watering",
            frequency_days=7,
            next_due=today + timedelta(days=7),
        )
        if toxic_alerts(plant, list(request.user.pets.all())):
            messages.warning(request, "⚠️ Warning: this plant may be toxic to one of your pets!")
        return redirect("plant_detail", plant.pk)
    return render(request, "form.html", {
        "title": "Add a plant",
        "form": form,
        "multipart": True,
        "submit": "Save plant",
    })


@login_required
def plant_edit(request, pk):
    plant = get_object_or_404(Plant, pk=pk, owner=request.user)
    form = PlantForm(request.POST or None, request.FILES or None, instance=plant)
    if request.method == "POST" and form.is_valid():
        plant = form.save(commit=False)
        if "photo" in request.FILES:  # a new photo was chosen; otherwise keep the current one
            photo_name, photo_content = prepare_photo(request.FILES["photo"])
            plant.photo.save(photo_name, photo_content, save=False)
        plant.save()
        return redirect(plant)
    return render(request, "form.html", {
        "title": f"Edit {plant}",
        "form": form,
        "multipart": True,
        "submit": "Save changes",
    })


@login_required
def plant_detail(request, pk):
    plant = get_object_or_404(Plant, pk=pk, owner=request.user)
    return render(request, "plants/detail.html", {
        "plant": plant,
        "scan": plant.scans.first(),
        "alerts": toxic_alerts(plant, list(request.user.pets.all())),
        "tasks": plant.tasks.filter(active=True),
        "task_form": TaskForm(kinds=PLANT_KINDS),
    })


def _add_task(request, target, kinds, back):
    form = TaskForm(request.POST, kinds=kinds)
    if form.is_valid():
        t = form.save(commit=False)
        t.owner = request.user
        for k, v in target.items():
            setattr(t, k, v)
        if not t.title:
            t.title = t.get_kind_display()
        t.save()
    else:
        messages.error(request, "Please fill in the form correctly.")
    return redirect(back)


@login_required
@require_POST
def plant_add_task(request, pk):
    plant = get_object_or_404(Plant, pk=pk, owner=request.user)
    return _add_task(request, {"plant": plant}, PLANT_KINDS, plant)


@login_required
@require_POST
def plant_delete(request, pk):
    get_object_or_404(Plant, pk=pk, owner=request.user).delete()
    return redirect("plant_list")


# ---------- pets ----------
@login_required
def pet_list(request):
    return render(request, "pets/list.html", {"pets": Pet.objects.filter(owner=request.user)})


@login_required
def pet_new(request):
    form = PetForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        pet = form.save(commit=False)
        pet.owner = request.user
        _save_pet_photo(request, pet)
        pet.save()
        _warn_toxic_plants(request, pet)
        return redirect("pet_detail", pet.pk)
    return render(request, "form.html", {"title": "Add a pet 🐾", "form": form, "multipart": True, "submit": "Save"})


@login_required
def pet_edit(request, pk):
    pet = get_object_or_404(Pet, pk=pk, owner=request.user)
    old_species = pet.species
    form = PetForm(request.POST or None, request.FILES or None, instance=pet)
    if request.method == "POST" and form.is_valid():
        pet = form.save(commit=False)
        _save_pet_photo(request, pet)
        pet.save()
        if pet.species != old_species:
            _warn_toxic_plants(request, pet)
        return redirect("pet_detail", pet.pk)
    return render(request, "form.html", {
        "title": f"Edit {pet.name}'s profile",
        "form": form,
        "multipart": True,
        "submit": "Save changes",
    })


@login_required
def pet_detail(request, pk):
    pet = get_object_or_404(Pet, pk=pk, owner=request.user)
    return render(request, "pets/detail.html", {
        "pet": pet,
        "photo_scan": pet.scans.first(),
        "toxic_plants": toxic_plants_for(pet, list(request.user.plants.all())),
        "tasks": pet.tasks.filter(active=True),
        "vaccine_form": VaccineForm(pet),
        "task_form": TaskForm(kinds=PET_KINDS),
    })


@login_required
@require_POST
def pet_add_vaccine(request, pk):
    pet = get_object_or_404(Pet, pk=pk, owner=request.user)
    form = VaccineForm(pet, request.POST)
    if form.is_valid():
        rule, given = form.cleaned_data["rule"], form.cleaned_data["given_on"]
        CareTask.objects.create(
            owner=request.user, pet=pet, kind="vaccin", title=rule.vaccine,
            frequency_days=rule.interval_days, next_due=given + timedelta(days=rule.interval_days),
            last_done=given, doses_left=rule.boosters,
        )
    else:
        messages.error(request, "Choose a vaccine and a valid date.")
    return redirect(pet)


@login_required
@require_POST
def pet_add_task(request, pk):
    pet = get_object_or_404(Pet, pk=pk, owner=request.user)
    return _add_task(request, {"pet": pet}, PET_KINDS, pet)


@login_required
@require_POST
def pet_delete(request, pk):
    get_object_or_404(Pet, pk=pk, owner=request.user).delete()
    return redirect("pet_list")


@login_required
def pet_identify(request):
    if request.method != "POST":
        return _camera(request, "pet")
    form = PetScanForm(request.POST, request.FILES)
    if not form.is_valid():
        return _camera_error(request, "pet", form)
    photo_name, photo_content = prepare_photo(form.cleaned_data["photo"])
    scan = Scan(owner=request.user, kind="animal")
    scan.image.save(photo_name, photo_content, save=False)
    scan.save()
    cands = ai.identify(scan.image.path, "animal")
    top = cands[0] if cands else {}
    rep = ai.pet_advice(scan.image.path, top.get("species", ""), top.get("common_name", ""))
    scan.species, scan.common_name, scan.score = top.get("species", ""), top.get("common_name", ""), top.get("score", 0)
    scan.candidates = cands
    scan.health, scan.diagnosis, scan.advice, scan.confidence = (
        rep["health"], rep["diagnosis"], rep["advice"], rep["confidence"])
    scan.save()
    return _camera_done(request, reverse("scan_detail", args=[scan.pk]))


@login_required
def scan_detail(request, pk):
    scan = get_object_or_404(Scan, pk=pk, owner=request.user, kind="animal")
    initial = {
        "name": scan.common_name or scan.species or "New pet",
        "species": _pet_species_from_identification(scan.common_name),
        "location": "interior",
    }
    return render(request, "scan_detail.html", {
        "scan": scan,
        "save_pet_form": SaveIdentifiedPetForm(initial=initial),
    })


def _pet_species_from_identification(common_name):
    # English names come from labels.py; Romanian ones are kept for scans saved before the translation.
    name = common_name.casefold()
    if name in ("dog", "câine"):
        return "caine"
    if name in ("cat", "pisică"):
        return "pisica"
    if name in ("rabbit", "iepure"):
        return "iepure"
    if name == "hamster":
        return "hamster"
    if any(bird in name for bird in ("budgie", "cockatiel", "canary", "parrot", "peruș", "nimf", "canar", "papagal")):
        return "pasare"
    return "altul"


@login_required
@require_POST
def scan_save_pet(request, pk):
    scan = get_object_or_404(Scan, pk=pk, owner=request.user, kind="animal")
    if scan.pet_id:
        return redirect(scan.pet)

    form = SaveIdentifiedPetForm(request.POST)
    if form.is_valid():
        pet = Pet.objects.create(
            owner=request.user,
            name=form.cleaned_data["name"],
            species=form.cleaned_data["species"],
            location=form.cleaned_data["location"],
            photo=scan.image.name,  # the identification photo becomes the profile photo
        )
        _warn_toxic_plants(request, pet)
        scan.pet = pet
        scan.save(update_fields=["pet"])
        return redirect(pet)

    return render(request, "scan_detail.html", {"scan": scan, "save_pet_form": form})


# ---------- tasks ----------
@login_required
@require_POST
def task_done(request, pk):
    get_object_or_404(CareTask, pk=pk, owner=request.user).mark_done()
    return HttpResponse("", headers={"HX-Refresh": "true"})


@login_required
@require_POST
def task_snooze(request, pk):
    get_object_or_404(CareTask, pk=pk, owner=request.user, active=True).snooze()
    return HttpResponse("", headers={"HX-Refresh": "true"})


@login_required
@require_POST
def task_delete(request, pk):
    get_object_or_404(CareTask, pk=pk, owner=request.user).delete()
    return HttpResponse("", headers={"HX-Refresh": "true"})


# ---------- forum ----------
@login_required
def forum_list(request):
    cat = request.GET.get("c", "")
    qs = Post.objects.filter(is_hidden=False).select_related("author").annotate(
        vote_count=Count("votes", distinct=True),
        comment_count=Count("comments", filter=Q(comments__is_hidden=False), distinct=True),
    )
    if cat in ("plante", "animale"):
        qs = qs.filter(category=cat)
    posts = list(qs[:100])
    voted = set(Vote.objects.filter(user=request.user, post__in=posts).values_list("post_id", flat=True))
    for p in posts:
        p.voted = p.pk in voted
    return render(request, "forum/list.html", {"posts": posts, "cat": cat})


@login_required
def post_new(request):
    form = PostForm(request.POST or None, initial={"category": request.GET.get("c", "plante")})
    if request.method == "POST" and form.is_valid():
        ok, why = ai.moderate(form.cleaned_data["title"] + "\n" + form.cleaned_data["body"])
        if ok:
            post = form.save(commit=False)
            post.author = request.user
            post.save()
            return redirect(post)
        messages.error(request, f"Your post was rejected by moderation. {why}")
    return render(request, "form.html", {"title": "New post", "form": form, "submit": "Publish", "wait": True})


@login_required
def post_detail(request, pk):
    post = get_object_or_404(Post, pk=pk, is_hidden=False)
    form = CommentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        ok, why = ai.moderate(form.cleaned_data["body"])
        if ok:
            c = form.save(commit=False)
            c.post, c.author = post, request.user
            c.save()
            return redirect(post)
        messages.error(request, f"Your comment was rejected by moderation. {why}")
    return render(request, "forum/detail.html", {
        "post": post, "form": form,
        "comments": post.comments.filter(is_hidden=False).select_related("author"),
        "count": post.votes.count(),
        "voted": post.votes.filter(user=request.user).exists(),
    })


@login_required
def post_edit(request, pk):
    post = get_object_or_404(Post, pk=pk, author=request.user, is_hidden=False)
    form = PostForm(request.POST or None, instance=post)
    if request.method == "POST" and form.is_valid():
        ok, why = ai.moderate(form.cleaned_data["title"] + "\n" + form.cleaned_data["body"])
        if ok:
            form.save()
            messages.success(request, "Your post was updated.")
            return redirect(post)
        messages.error(request, f"Your post was rejected by moderation. {why}")
    return render(request, "form.html", {"title": "Edit post", "form": form, "submit": "Save changes", "wait": True})


@login_required
@require_POST
def post_delete(request, pk):
    get_object_or_404(Post, pk=pk, author=request.user).delete()
    messages.success(request, "Your post was deleted.")
    return redirect("forum_list")


@login_required
def comment_edit(request, pk):
    comment = get_object_or_404(Comment, pk=pk, author=request.user, is_hidden=False, post__is_hidden=False)
    form = CommentForm(request.POST or None, instance=comment)
    if request.method == "POST" and form.is_valid():
        ok, why = ai.moderate(form.cleaned_data["body"])
        if ok:
            form.save()
            return redirect(comment.post)
        messages.error(request, f"Your comment was rejected by moderation. {why}")
    return render(request, "form.html", {"title": "Edit comment", "form": form, "submit": "Save changes", "wait": True})


@login_required
@require_POST
def comment_delete(request, pk):
    comment = get_object_or_404(Comment, pk=pk, author=request.user)
    post = comment.post
    comment.delete()
    return redirect(post) if not post.is_hidden else redirect("forum_list")


@login_required
@require_POST
def post_vote(request, pk):
    post = get_object_or_404(Post, pk=pk, is_hidden=False)
    vote, created = Vote.objects.get_or_create(user=request.user, post=post)
    if not created:
        vote.delete()
    return render(request, "_vote.html", {"post": post, "count": post.votes.count(), "voted": created})


# ---------- account ----------
@login_required
def account(request):
    form = AccountForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your details were saved.")
        return redirect("account")
    return render(request, "account.html", {
        "form": form,
        "has_password": request.user.has_usable_password(),
        "google": request.user.socialaccount_set.filter(provider="google").exists(),
        "counts": {
            "plants": request.user.plants.count(),
            "pets": request.user.pets.count(),
            "posts": request.user.posts.count(),
        },
    })


@login_required
@require_POST
def account_delete(request):
    user = request.user
    if request.POST.get("confirm", "").strip() != user.username:
        messages.error(request, "Type your username exactly to confirm deleting your account.")
        return redirect("account")
    logout(request)
    user.delete()  # plants, pets, reminders, scans, posts and comments are deleted with it
    messages.success(request, "Your account and all its data were deleted.")
    return redirect("login")


# ---------- push + PWA ----------
@login_required
@require_POST
def push_subscribe(request):
    try:
        data = json.loads(request.body)
        endpoint, keys = data["endpoint"], data["keys"]
        PushSubscription.objects.update_or_create(
            endpoint=endpoint,
            defaults={"user": request.user, "p256dh": keys["p256dh"], "auth": keys["auth"]},
        )
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"ok": False}, status=400)
    return JsonResponse({"ok": True})


@login_required
@require_POST
def push_test(request):
    n = push.send_to_user(request.user, "Flauna 🌿", "Notifications are working!", "/")
    if n:
        messages.success(request, "Notification sent. You should receive it in a few seconds.")
    else:
        messages.error(request, "Could not send it. Press \"Enable\" first and check the VAPID keys in .env.")
    return redirect("home")


def service_worker(request):
    js = (settings.BASE_DIR / "core" / "static" / "sw.js").read_text()
    return HttpResponse(js, content_type="application/javascript",
                        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"})


def manifest(request):
    return JsonResponse({
        "name": "Flauna",
        "short_name": "Flauna",
        "description": "Care for plants and pets",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#f6f7f1",
        "theme_color": "#214b3b",
        "icons": [
            {"src": static("icons/icon-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": static("icons/icon-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    }, content_type="application/manifest+json")
