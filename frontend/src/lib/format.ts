export const categoryLabel: Record<string, string> = {
  general: 'General design', branding: 'Branding', graphic_design: 'Graphic design', house_layout: 'Spatial design',
};

export function dateLabel(value?: string) {
  return value ? new Intl.DateTimeFormat('en', { month: 'short', day: 'numeric', year: 'numeric' }).format(new Date(value)) : '';
}

export function fileSize(bytes: number) {
  const scale = bytes >= 1024 * 1024 ? 1024 * 1024 : 1024;
  return bytes < 1024 ? `${bytes} B` : `${(bytes / scale).toFixed(1)} ${scale === 1024 ? 'KB' : 'MB'}`;
}

export const jobLabel: Record<string, string> = {
  generate: 'Generate designs', refine: 'Improve design', ab_test: 'Compare concepts', trend: 'Explore styles',
  batch: 'Bulk generation', review: 'Review design', project_review: 'Project review', project_revision: 'Generate revision',
  platform_pack: 'Resize for platforms', text_overlay: 'Add typography', remove_bg: 'Remove background',
  campaign: 'Create campaign', drive_upload: 'Export to Drive',
};
