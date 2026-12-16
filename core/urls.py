from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("login/", views.login_page, name="login"),
    # plants
    path("plants/", views.plant_list, name="plant_list"),
    path("plants/scan/", views.plant_scan, name="plant_scan"),
    path("plants/new/", views.plant_new, name="plant_new"),
    path("plants/<int:pk>/", views.plant_detail, name="plant_detail"),
    path("plants/<int:pk>/edit/", views.plant_edit, name="plant_edit"),
    path("plants/<int:pk>/task/", views.plant_add_task, name="plant_add_task"),
    path("plants/<int:pk>/delete/", views.plant_delete, name="plant_delete"),
    # pets
    path("pets/", views.pet_list, name="pet_list"),
    path("pets/new/", views.pet_new, name="pet_new"),
    path("pets/identify/", views.pet_identify, name="pet_identify"),
    path("pets/<int:pk>/edit/", views.pet_edit, name="pet_edit"),
    path("pets/<int:pk>/", views.pet_detail, name="pet_detail"),
    path("pets/<int:pk>/vaccine/", views.pet_add_vaccine, name="pet_add_vaccine"),
    path("pets/<int:pk>/task/", views.pet_add_task, name="pet_add_task"),
    path("pets/<int:pk>/delete/", views.pet_delete, name="pet_delete"),
    path("scan/<int:pk>/save-pet/", views.scan_save_pet, name="scan_save_pet"),
    path("scan/<int:pk>/", views.scan_detail, name="scan_detail"),
    # tasks
    path("tasks/<int:pk>/done/", views.task_done, name="task_done"),
    path("tasks/<int:pk>/snooze/", views.task_snooze, name="task_snooze"),
    path("tasks/<int:pk>/delete/", views.task_delete, name="task_delete"),
    # forum
    path("forum/", views.forum_list, name="forum_list"),
    path("forum/new/", views.post_new, name="post_new"),
    path("forum/<int:pk>/", views.post_detail, name="post_detail"),
    path("forum/<int:pk>/vote/", views.post_vote, name="post_vote"),
    path("forum/<int:pk>/edit/", views.post_edit, name="post_edit"),
    path("forum/<int:pk>/delete/", views.post_delete, name="post_delete"),
    path("forum/comments/<int:pk>/edit/", views.comment_edit, name="comment_edit"),
    path("forum/comments/<int:pk>/delete/", views.comment_delete, name="comment_delete"),
    # account
    path("account/", views.account, name="account"),
    path("account/delete/", views.account_delete, name="account_delete"),
    # push + PWA
    path("push/subscribe/", views.push_subscribe, name="push_subscribe"),
    path("push/test/", views.push_test, name="push_test"),
    path("sw.js", views.service_worker, name="sw"),
    path("manifest.webmanifest", views.manifest, name="manifest"),
]
