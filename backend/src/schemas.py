from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints

DesignField = Annotated[str, Field(max_length=500)]
Prompt = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
AssetId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
Preset = Literal["instagram_post", "instagram_story", "linkedin_post", "x_post", "youtube_thumbnail"]


class DesignBrief(BaseModel):
    subject: Optional[DesignField] = None
    use_case: Optional[DesignField] = None
    style: Optional[DesignField] = None
    palette: Optional[DesignField] = None
    aspect_ratio: Optional[DesignField] = None
    medium: DesignField = "digital illustration"
    mood: Optional[DesignField] = None
    text_to_include: Optional[Annotated[str, Field(max_length=200)]] = None
    target_platform: Optional[DesignField] = None
    brand_requirements: Optional[DesignField] = None


class ChatRequest(BaseModel):
    session_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    message: Prompt
    project_id: AssetId | None = None
    brand_kit_id: AssetId | None = None
    aspect_ratio: Literal["1:1", "16:9", "9:16", "4:5", "3:2", "2:3"] | None = None
    target_platform: DesignField | None = None


class ChatResponse(BaseModel):
    session_id: str
    revision: int | None = None
    reply: str
    is_complete: bool = False
    brief: DesignBrief
    generated_image_url: Optional[str] = None
    generated_image_urls: Optional[List[str]] = None
    mock: bool = False
    generation_prompt: str | None = None


class ProjectBrief(BaseModel):
    intended_use: str = Field(default="", max_length=500)
    audience: str = Field(default="", max_length=500)
    requirements: List[Annotated[str, Field(min_length=1, max_length=500)]] = Field(
        default_factory=list, max_length=30
    )
    constraints: List[Annotated[str, Field(min_length=1, max_length=500)]] = Field(
        default_factory=list, max_length=30
    )
    assumptions: List[Annotated[str, Field(min_length=1, max_length=500)]] = Field(
        default_factory=list, max_length=30
    )
    unknowns: List[Annotated[str, Field(min_length=1, max_length=500)]] = Field(
        default_factory=list, max_length=30
    )
    style_direction: str = Field(default="", max_length=500)


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    category: Literal["general", "house_layout", "branding", "graphic_design"]
    brief: ProjectBrief = Field(default_factory=ProjectBrief)
    workspace_id: AssetId | None = None
    brand_kit_id: AssetId | None = None


class ProjectUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    category: Literal["general", "house_layout", "branding", "graphic_design"]
    brief: ProjectBrief

    brand_kit_id: AssetId | None = None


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


class AssetRequest(BaseModel):
    asset_id: AssetId


class PlatformPackRequest(AssetRequest):
    presets: List[Preset] = Field(min_length=1, max_length=5)


class TextOverlayRequest(AssetRequest):
    heading: str = Field(min_length=1, max_length=200)
    subheading: Optional[str] = Field(default=None, max_length=200)
    position: Literal["top", "center", "bottom"] = "bottom"
    font_size: int = Field(default=80, ge=8, le=250)
    text_color: str = Field(default="#FFFFFF", pattern=r"^#[0-9a-fA-F]{6}$")
    add_backplate: bool = True
    backplate_opacity: int = Field(default=170, ge=0, le=255)
    text_shadow: bool = True


class CampaignRequest(AssetRequest):
    main_heading: str = Field(default="Coming Soon", min_length=1, max_length=200)
    sub_heading: Optional[str] = Field(default="Stay Tuned", max_length=200)


class RefinementRequest(BaseModel):
    prompt: Prompt
    iterations: int = Field(default=3, ge=1, le=4)


class ABTestRequest(BaseModel):
    prompt: Prompt


class TrendGenRequest(BaseModel):
    prompt: Prompt
