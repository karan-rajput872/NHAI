export type EngineeringDomain =
  | 'project_alignment'
  | 'road_geometry'
  | 'pavement_design'
  | 'bridges_structures'
  | 'traffic_transportation'
  | 'hydrology_drainage'
  | 'geotechnical_investigation'
  | 'boq_cost_estimates';

export type ExtractionStatus =
  | 'extracted'
  | 'partial'
  | 'pending'
  | 'failed'
  | 'unverified';

export interface ExtractionEvidence {
  evidence_id: string;
  document_id: string | null;
  document_name: string | null;
  page_number: number | null;
  section_reference: string | null;
  table_id?: string | null;
  row_index?: number | null;
  bbox?: [number, number, number, number] | null;
  source_snippet: string | null;
}

export interface ExtractedParameter {
  parameter_id: string;
  parameter_name: string;
  domain: EngineeringDomain;
  extracted_value: string | number | null;
  unit: string | null;
  source_document_id: string | null;
  source_document_name: string | null;
  page_number: number | null;
  section_reference: string | null;
  table_reference?: string | null;
  row_index?: number | null;
  bbox?: [number, number, number, number] | null;
  source_snippet: string | null;
  confidence: number | null;
  extraction_status: ExtractionStatus;
  evidence?: ExtractionEvidence[];
}

export interface ExtractionRecord {
  project_id: string;
  extraction_status: 'not_started' | 'in_progress' | 'completed' | 'failed';
  total_parameters: number | null;
  documents_processed: number | null;
  updated_at: string | null;
  parameters: ExtractedParameter[];
}

export interface EngineeringDomainMeta {
  id: EngineeringDomain;
  label: string;
  shortLabel: string;
  description: string;
  supportedParameters: string[];
}

export const ENGINEERING_DOMAINS: EngineeringDomainMeta[] = [
  {
    id: 'project_alignment',
    label: 'Project & Alignment',
    shortLabel: 'Alignment',
    description: 'Corridor chainage limits, stretch length, and alignment extents.',
    supportedParameters: [
      'Project chainage',
      'Total corridor length',
      'Start chainage',
      'End chainage',
    ],
  },
  {
    id: 'road_geometry',
    label: 'Road Geometry',
    shortLabel: 'Geometry',
    description: 'Cross-sectional widths, design speed, lanes, and horizontal curvature.',
    supportedParameters: [
      'Design speed',
      'Carriageway width',
      'Shoulder width',
      'Lane configuration',
      'Horizontal curve radius',
    ],
  },
  {
    id: 'pavement_design',
    label: 'Pavement Design',
    shortLabel: 'Pavement',
    description: 'Flexible/rigid crust composition, layer thicknesses, and design MSA.',
    supportedParameters: [
      'Pavement composition',
      'Bituminous layer thickness',
      'Granular layer thickness',
      'Design traffic',
    ],
  },
  {
    id: 'bridges_structures',
    label: 'Bridges & Structures',
    shortLabel: 'Structures',
    description: 'Major/minor bridges, ROBs, flyovers, span arrangements, and dimensions.',
    supportedParameters: [
      'Structure identification',
      'Bridge chainage',
      'Bridge length',
      'Number of spans',
      'Span configuration',
      'Structural dimensions',
    ],
  },
  {
    id: 'traffic_transportation',
    label: 'Traffic & Transportation',
    shortLabel: 'Traffic',
    description: 'Traffic surveys, AADT, growth projections, and cumulative design MSA.',
    supportedParameters: [
      'AADT',
      'Traffic growth rate',
      'Design traffic in MSA',
    ],
  },
  {
    id: 'hydrology_drainage',
    label: 'Hydrology & Drainage',
    shortLabel: 'Hydrology',
    description: 'Catchment characteristics, design flood discharge, and culvert sizing.',
    supportedParameters: [
      'Catchment area',
      'Design discharge',
      'Culvert dimensions',
    ],
  },
  {
    id: 'geotechnical_investigation',
    label: 'Geotechnical Investigation',
    shortLabel: 'Geotech',
    description: 'Subgrade soil classification, soaked CBR values, and water table depth.',
    supportedParameters: [
      'Soil classification',
      'CBR value',
      'Groundwater level',
    ],
  },
  {
    id: 'boq_cost_estimates',
    label: 'BOQ & Cost Estimates',
    shortLabel: 'BOQ & Cost',
    description: 'Bill of quantities line items, quantities, unit rates, and estimated amounts.',
    supportedParameters: [
      'Item description',
      'Quantity',
      'Unit rate',
      'Estimated amount',
    ],
  },
];

export const ENGINEERING_DOMAIN_MAP: Record<
  EngineeringDomain,
  EngineeringDomainMeta
> = ENGINEERING_DOMAINS.reduce(
  (acc, domain) => {
    acc[domain.id] = domain;
    return acc;
  },
  {} as Record<EngineeringDomain, EngineeringDomainMeta>,
);
