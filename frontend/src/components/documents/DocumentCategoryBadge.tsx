import { DOCUMENT_CATEGORY_MAP } from '../../types/documentManagement';
import type { DprVolumeType } from '../../types/dpr';

interface DocumentCategoryBadgeProps {
  category: DprVolumeType;
  short?: boolean;
}

export function DocumentCategoryBadge({
  category,
  short = false,
}: DocumentCategoryBadgeProps) {
  const meta = DOCUMENT_CATEGORY_MAP[category];
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium ${meta.badgeClasses}`}
    >
      {short ? meta.shortLabel : meta.label}
    </span>
  );
}
