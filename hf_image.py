import os, base64
from dotenv import load_dotenv
load_dotenv()
from typing import List
try:
    from huggingface_hub import InferenceApi
except Exception:
    InferenceApi = None

HF_MODEL = os.environ.get("HF_IMAGE_MODEL", "runwayml/stable-diffusion-v1-5")
HF_TOKEN = os.environ.get("HF_TOKEN")

inf = None
if HF_TOKEN and InferenceApi:
    try:
        inf = InferenceApi(repo_id=HF_MODEL, token=HF_TOKEN)
    except Exception:
        inf = None


def prompt_for_topic(topic: str) -> str:
    """Generate a detailed prompt for image generation based on topic."""
    # Detect what type of content it might be
    topic_lower = topic.lower()
    
    # Educational infographic styles based on content
    if any(word in topic_lower for word in ['data type', 'structure', 'list', 'dict', 'array', 'variable']):
        style = "Educational technical infographic showing data structure with visual examples and labeled components"
    elif any(word in topic_lower for word in ['function', 'method', 'function', 'algorithm', 'process']):
        style = "Step-by-step flowchart infographic showing process flow with clear stages and connections"
    elif any(word in topic_lower for word in ['concept', 'theory', 'principle', 'law', 'definition']):
        style = "Conceptual diagram with central idea surrounded by supporting details and examples"
    elif any(word in topic_lower for word in ['chapter', 'section', 'overview', 'introduction']):
        style = "Comprehensive mindmap-style infographic showing main topic with connected subtopics"
    else:
        style = "Educational infographic summarizing key points with icons and labels"
    
    return (
        f"{style} for: {topic}\n"
        f"Design requirements:\n"
        f"- Colorful, vibrant, high contrast colors\n"
        f"- Clear, readable text labels and annotations\n"
        f"- Icons or visual representations of concepts\n"
        f"- Suitable for study notes and learning\n"
        f"- Modern flat design style\n"
        f"- Should explain this topic visually at a glance"
    )


def generate_image_for_prompt(prompt: str):
    if not inf:
        raise RuntimeError("HF_TOKEN not set or huggingface InferenceApi not available")
    result = inf(prompt, wait_for_model=True)
    if isinstance(result, dict) and "error" in result:
        raise RuntimeError(result["error"])
    b64 = None
    if isinstance(result, list):
        first = result[0]
        if isinstance(first, dict):
            b64 = first.get("generated_image") or first.get("image")
        elif isinstance(first, str):
            b64 = first
    elif isinstance(result, str):
        b64 = result
    elif isinstance(result, bytes):
        b64 = base64.b64encode(result).decode()
    if not b64:
        raise RuntimeError("no image returned from HF API")
    if b64.startswith("data:"):
        b64 = b64.split(",", 1)[1]
    return b64


def generate_images_for_topics(topics: List[str], max_images: int = 5):
    images = []
    count = 0
    for t in topics:
        if count >= max_images:
            break
        prompt = prompt_for_topic(t)
        try:
            b64 = generate_image_for_prompt(prompt)
            images.append({"topic": t, "image_base64": b64})
            count += 1
        except Exception as e:
            images.append({"topic": t, "error": str(e)})
    return images
