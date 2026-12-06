from pydantic import BaseModel, Field
from typing import Annotated, Optional, List, Literal

class DesignBrief(BaseModel):
    subject: Optional[str] = None
    use_case: Optional[str] = None
    style: Optional[str] = None
    palette: Optional[str] = None
    aspect_ratio: Optional[str] = None
    medium: str = "digital illustration"
    mood: Optional[str] = None
    text_to_include: Optional[str] = None

class ChatRequest(BaseModel):
    session_id: str
    message: str
    trial_id: Optional[str] = None

class ChatResponse(BaseModel):
    session_id: str
    reply: str
    is_complete: bool = False
    brief: DesignBrief
    generated_image_url: Optional[str] = None
    generated_image_urls: Optional[List[str]] = None

class StudyTrialStart(BaseModel):
    participant_pseudonym: str = Field(min_length=1, max_length=80)
    session_id: str = Field(min_length=1, max_length=80)
    condition: Literal["A", "B"]
    task_id: str = Field(min_length=1, max_length=120)
    task_set: str = Field(min_length=1, max_length=20)
    period: int = Field(ge=1)

class StudyDirectPrompt(BaseModel):
    trial_id: str = Field(min_length=1, max_length=64)
    prompt: str = Field(min_length=1, max_length=5000)

class StudyTrialAccept(BaseModel):
    output_id: str = Field(min_length=1, max_length=64)

class StudyTrialSaveVersion(BaseModel):
    output_id: str = Field(min_length=1, max_length=64)
    project_id: str = Field(min_length=1, max_length=64)

class ProjectBrief(BaseModel):
    intended_use: str = Field(default="", max_length=500)
    audience: str = Field(default="", max_length=500)
    requirements: List[Annotated[str, Field(min_length=1, max_length=500)]] = Field(default_factory=list, max_length=30)
    constraints: List[Annotated[str, Field(min_length=1, max_length=500)]] = Field(default_factory=list, max_length=30)
    assumptions: List[Annotated[str, Field(min_length=1, max_length=500)]] = Field(default_factory=list, max_length=30)
    unknowns: List[Annotated[str, Field(min_length=1, max_length=500)]] = Field(default_factory=list, max_length=30)
    style_direction: str = Field(default="", max_length=500)

class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    category: Literal["general", "house_layout", "branding", "graphic_design"]
    brief: ProjectBrief = Field(default_factory=ProjectBrief)

class ProjectUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    category: Literal["general", "house_layout", "branding", "graphic_design"]
    brief: ProjectBrief

class ReviewerFeedbackCreate(BaseModel):
    reviewer_name: str = Field(default="", max_length=80)
    clarity: int = Field(ge=1, le=5)
    usability: int = Field(ge=1, le=5)
    requirement_fit: int = Field(ge=1, le=5)
    visual_appeal: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=2000)

class RevisionItemCreate(BaseModel):
    version_id: str = Field(min_length=1, max_length=64)
    source_type: Literal["ai_suggestion", "reviewer_feedback", "owner"]
    source_id: str = Field(min_length=1, max_length=64)
    instruction: str = Field(min_length=1, max_length=2000)
    reason: str = Field(default="", max_length=1000)

class RevisionDecision(BaseModel):
    decision: Literal["accepted", "dismissed"]
    instruction: str = Field(min_length=1, max_length=2000)

class ShareLinkCreate(BaseModel):
    version_id: str = Field(min_length=1, max_length=64)

class PlatformPackRequest(BaseModel):
    image_path: str
    presets: List[str]

class TextOverlayRequest(BaseModel):
    image_path: str
    heading: str
    subheading: Optional[str] = None
    position: str = "bottom"
    font_size: int = 80
    text_color: str = "#FFFFFF"
    add_backplate: bool = True
    backplate_opacity: int = 170
    text_shadow: bool = True

class CampaignRequest(BaseModel):
    image_path: str
    main_heading: str = "Coming Soon"
    sub_heading: Optional[str] = "Stay Tuned"

class RemoveBgRequest(BaseModel):
    image_path: str

class RefinementRequest(BaseModel):
    prompt: str
    iterations: int = 3  # 1-4 recommended

class ABTestRequest(BaseModel):
    prompt: str

class TrendGenRequest(BaseModel):
    prompt: str
