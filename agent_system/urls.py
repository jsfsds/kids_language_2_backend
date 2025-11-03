"""
agent_system 应用的 URL 配置
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter

# 这里将添加 viewsets 和视图

router = DefaultRouter()

urlpatterns = [
    path("", include(router.urls)),
]
