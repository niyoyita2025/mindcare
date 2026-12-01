from rest_framework import routers
from .views import (
    AppointmentViewSet, AssessmentViewSet, MessageViewSet,
    AnnouncementViewSet, DashboardContentViewSet, UserViewSet
)

router = routers.DefaultRouter()
router.register(r'appointments', AppointmentViewSet)
router.register(r'assessments', AssessmentViewSet)
router.register(r'messages', MessageViewSet)
router.register(r'announcements', AnnouncementViewSet)
router.register(r'dashboard-content', DashboardContentViewSet)
router.register(r'users', UserViewSet)

urlpatterns = router.urls