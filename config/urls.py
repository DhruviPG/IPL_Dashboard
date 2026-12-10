"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path
from django.contrib.auth import views as auth_views
from analytics import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.dashboard, name='dashboard'),
    path('about/', views.about, name='about'),
    path('access-denied/', views.access_denied, name='access_denied'),
    path('import/', views.import_data, name='import_data'),
    path('explorer/', views.match_explorer, name='match_explorer'),
    path('predict/', views.predict, name='predict'),
    path('history/', views.prediction_history, name='prediction_history'),
    path('insights/', views.season_insights, name='season_insights'),
    path('venues/', views.venue_impact, name='venue_impact'),
    path('head-to-head/', views.head_to_head, name='head_to_head'),
    path('players/', views.player_tracker, name='player_tracker'),
    path('caps/', views.cap_tracker, name='cap_tracker'),
    path('recommendations/', views.recommendations, name='recommendations'),
    path('login/', views.login_view, name='login'),
    path('register/', views.register, name='register'),
    path('password-change/', auth_views.PasswordChangeView.as_view(
        template_name='registration/password_change_form.html',
        success_url='/password-change/done/'
    ), name='password_change'),
    path('password-change/done/', auth_views.PasswordChangeDoneView.as_view(
        template_name='registration/password_change_done.html'
    ), name='password_change_done'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
]
