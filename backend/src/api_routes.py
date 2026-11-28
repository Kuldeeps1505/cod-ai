from fastapi import APIRouter

from .api import accounts, assets, collaboration, editor, generation, integrations, jobs, projects

router = APIRouter()
for module in (accounts, assets, projects, generation, integrations, jobs, collaboration, editor):
    router.include_router(module.router)
