from app.ai.errors import GradCAMNotAvailableError
from app.models.user import AIAnalysis, Scan


def generate_gradcam(scan: Scan, analysis: AIAnalysis) -> str:
    raise GradCAMNotAvailableError(
        "Grad-CAM is unavailable: no verified model architecture, target layer, "
        "and trained weights are configured."
    )