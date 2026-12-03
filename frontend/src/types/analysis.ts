export interface BoundingBox {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

export interface SourceLocation {
  page_number: number;
  block_id: string;
  line_ids: string[];
  bbox: BoundingBox | null;
  start_offset: number;
  end_offset: number;
}

export interface EntityBboxGroup {
  entity_id: string;
  label: string;
  page_number: number;
  bboxes: BoundingBox[];
}

export interface ExtractedValue {
  label: string;
  raw_label: string;
  value: string;
  numeric_value: number | null;
  unit: string | null;
  currency: string | null;
}

export interface KfsMatch {
  clause_id: string;
  document_id: string;
  similarity: number | null;
  original_text?: string;
  page_number?: number;
}

export interface FinancialCondition {
  clause_id: string;
  category: string;
  friendly_category: string;
  classification_confidence: number | null;
  classification_method: string | null;
  extracted_values: ExtractedValue[];
  amounts_summary: string;
  explanation: string;
  explanation_method: string;
  validation_status: "Verified" | "Needs Review";
  validation_checks: Record<string, boolean>;
  validation_issues: string[];
  nli_validation_label?: string | null;
  fallback_used: boolean;
  fallback_message?: string | null;
  original_text: string;
  cleaned_text: string;
  page_number: number;
  page_numbers: number[];
  section_heading: string | null;
  clause_number: string | null;
  source_locations: SourceLocation[];
  entity_bboxes: EntityBboxGroup[];
  attention_flag: boolean;
  attention_kind: string | null;
  flag_reason: string | null;
  why_it_matters: string;
  why_pay_attention: string | null;
  applicability_conditions: string[];
  exceptions: string[];
  disclosure_status: string;
  disclosure_reason?: string;
  kfs_matches: KfsMatch[];
}

export interface NliPrediction {
  label: "ENTAILMENT" | "NEUTRAL" | "CONTRADICTION";
  probabilities: {
    ENTAILMENT: number;
    NEUTRAL: number;
    CONTRADICTION: number;
  };
}

export interface PossibleContradiction {
  clause_a_id: string;
  clause_b_id: string;
  clause_a_document_id: string;
  clause_b_document_id: string;
  clause_a_page: number;
  clause_b_page: number;
  clause_a_text: string;
  clause_b_text: string;
  nli_forward: NliPrediction | null;
  nli_reverse: NliPrediction | null;
  nli_summary_label: string;
  financial_assessment: "POSSIBLE_CONTRADICTION" | "REQUIRES_REVIEW";
  contradiction_confidence: null;
  nli_contradiction_score: number | null;
  confidence_kind: string;
  reason: string;
  requires_human_review: true;
  clause_a_source_locations: SourceLocation[];
  clause_b_source_locations: SourceLocation[];
  clause_a_entity_bboxes: EntityBboxGroup[];
  clause_b_entity_bboxes: EntityBboxGroup[];
}

export interface PageMeta {
  page_number: number;
  width: number;
  height: number;
  extraction_method: string;
  ocr_applied: boolean;
  ocr_mean_confidence: number | null;
}

export interface LoanOverview {
  loan_amount: string | null;
  interest_rate: string | null;
  loan_tenure: string | null;
  emi: string | null;
  processing_fee: string | null;
  financial_conditions_count: number;
}

export interface ExtractedClause {
  clause_id: string;
  original_text: string;
  cleaned_text: string;
  simplified_text: string;
  page_number: number;
  page_numbers: number[];
  section_heading?: string | null;
  source_locations: SourceLocation[];
  entity_bboxes: EntityBboxGroup[];
}

export interface PresentationLayer {
  unique_conditions: Array<FinancialCondition & { clause_ids: string[]; mention_count: number }>;
  categories: Array<{ category: string; label: string; unique_count: number; mention_count: number; clause_ids: string[] }>;
  prioritized_findings: Array<FinancialCondition & { clause_ids: string[]; mention_count: number }>;
  potential_contradictions: PossibleContradiction[];
  executive_summary: { obligation_count: number; review_count: number; contradiction_count: number };
}

export interface CategoryDistributionPoint {
  category: string;
  label: string;
  count: number;
}

export interface MonetaryChargePoint {
  label: string;
  short_label: string;
  entity_label: string;
  amount: number;
  formatted: string;
  currency: string;
  page_number: number;
  clause_id: string;
}

export interface PercentageRatePoint {
  label: string;
  short_label: string;
  entity_label: string;
  rate: number;
  formatted: string;
  period: string;
  page_number: number;
  clause_id: string;
}

export interface ChartData {
  category_distribution: CategoryDistributionPoint[];
  monetary_charges: MonetaryChargePoint[];
  percentage_rates: PercentageRatePoint[];
}

export interface AnalysisResponse {
  document_id: string;
  filename: string;
  total_pages: number;
  document_type: string;
  analysis_mode: "ml" | "rules";
  classifier_used: string;
  nli_available: boolean;
  overview: LoanOverview;
  conditions: FinancialCondition[];
  extracted_clauses?: ExtractedClause[];
  important_conditions: FinancialCondition[];
  inconsistencies: PossibleContradiction[];
  entities: Array<{
    entity_id: string;
    label: string;
    friendly_label: string;
    surface_text: string;
    normalized_value: string | null;
    numeric_value: number | null;
    unit: string | null;
    currency: string | null;
    clause_id: string;
    page_number: number;
    bboxes: BoundingBox[];
  }>;
  pages: PageMeta[];
  charts: ChartData;
  presentation?: PresentationLayer;
  notices: string[];
  warnings: Array<{
    code: string;
    message: string;
    severity: string;
    page_number: number | null;
    clause_id: string | null;
  }>;
  disclaimer: string;
}

export interface HealthResponse {
  status: string;
  analysis_mode: "ml" | "rules";
  classifier_used: string;
  nli_available: boolean;
  ocr_available: boolean;
  tesseract_version: string | null;
  notices: string[];
}
