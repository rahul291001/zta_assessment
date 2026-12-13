// Shapes of out/report/dashboard.json (produced by src/oreta/presentation.py).
export type Dict<T = number> = Record<string, T>

export interface Link { text: string; url: string; from_test?: string }
export interface Caveat { type: string; text: string; test_id?: string }
export interface Recommendation {
  control_id: string; control_name: string; domain: string; tier: string; assurance: string
  expected_state: string
  observed_state: { test_id: string; title: string; result: string; zta_status: string }[]
  actions: { step: string; from_test: string; references: Link[] }[]
  where_to_configure: Link[]
  licence_prerequisites: { test_id: string; zta_label: string; product: string }[]
  applicability_rule: string | null
  remediation_planning: Dict<{ user_impact: string; implementation_effort: string }>
  caveats: Caveat[]
}
export interface Factor { value: number | null; source: string; inputs: unknown }
export interface ControlScore {
  control: string; severity: number; priority: number
  factors: Record<string, Factor>; weights: Dict; contributions: Dict
  confidence: { value: number; assurance: { value: number; inputs: string }; applicability: { value: number; inputs: string } }
}
export interface Issue {
  issue_id: string; title: string; priority: number; top_rank?: number; backup_rank?: number
  overall_rank?: number; why_not_top?: string; tied_with_top: boolean; redundant_with?: string[] | null
  evidence_status: 'confirmed' | 'unconfirmed'; backup_section?: string | null; control_tests: Record<string, string[]>
  confirmed: boolean; max_tier: string; controls: string[]; test_ids: string[]
  correlation: { id: string; label: string; rationale: string } | null
  control_scores: ControlScore[]
  remediation_planning: Dict<{ user_impact: string; implementation_effort: string }>
  recommendations: Recommendation[]
  group_recommendation: { summary: string; where_to_configure: Link[]; root_cause_status: string } | null
}
export interface RankingView {
  label: string; top_statement: string; top: Issue[]; backup: Issue[]; buckets: Dict
  sensitivity: { min_top_jaccard: number; always_in_top: string[]; boundary_items: string[];
    variants: { variant: string; top_jaccard: number; entered: string[]; left: string[] }[] }
  composition_change?: { controls_added_to_top: string[]; changes_composition: boolean }
}
export interface EvidenceItem {
  test_id: string; title: string; role: string; assessment_status: string; evidence_state: string
  outcome: string | null; evidence_basis: string | null; evidence_note: string | null
  observed_summary: string | null; original_severity: string; minimum_license: string[]
}
export interface Control {
  id: string; domain: string; pillar?: string | null; name: string; objective: string; expected_state: string; tier: string
  rationale: string; control_result: string; assurance: string; result_reason: string
  applicability: string; applicability_reason: string; applicability_reason_code: string
  evidence_gaps: Dict; conflicts: string[]; evidence: EvidenceItem[]
  evidence_completeness: { mapped_tests: number; applicable_tests: number; evaluated_tests: number; unable_tests: number
    not_evaluated_tests: number; absent_from_export: number; not_applicable: number; complete: boolean; label: string }
  microsoft_guidance: Link[]; recommendation: Recommendation | null
  gap_next_steps: { how_to_assess: { zta_reason: string; tests: string[] }[] } | null
}
export interface TestRow {
  test_id: string; title: string; pillar?: string[]; category?: string; zta_status: string
  skip_reason: string | null; evidence_state: string; zta_risk?: string; user_impact?: string; effort?: string
  minimum_license?: string[]; result: string | null; evidence_basis?: string | null; evidence_rule?: string | null
  evidence_note?: string | null; conflicts?: string[]; controls: { control: string; role: string }[]
  home: string; future_ai_domain?: boolean; disposition: string; source: { file: string; index?: number }
}
export interface DomainRollup {
  name: string; controls: number; results: Dict; assessed_controls: number
  assessment_coverage: number; deviation_rate_of_assessed: number | null; deviations_by_tier: Dict
}
export interface PillarRollup extends DomainRollup {
  status: 'baseline' | 'not_covered' | 'deferred' | string; order?: number; zta_pillar?: string; note?: string | null; sub_areas: string[]
}
/** One row of GET /api/assessments (operator labels + processing status; overview only when completed). */
export interface Assessment {
  run_id: string; organisation: string; assessment: string; data_class: string
  status: 'completed' | 'failed' | 'incompatible' | 'processing'; status_text?: string; authorisation_recorded?: boolean
  zta_version?: string; zta_executed_at?: string; catalogue_version?: string; baseline_name?: string; controls_total?: number
  assessed_controls?: number; deviations?: number; not_assessed?: number; priority_findings?: number
  redaction_complete?: boolean
}
export interface CorrelationGroup {
  id: string; kind: string; label: string; root_cause_status: string; title: string
  controls: string[]; tests: string[]; rationale: string; configuration_object?: string
  log_evidence?: Record<string, { resource: string; log: string; line: number }[]>
}
export interface Dashboard {
  meta: {
    zta_version: string; zta_executed_at: string; pipeline_version: string; catalogue_version: string; baseline_name?: string
    evidence_rules_version: string; scoring_config: { version: string; status: string }
    correlation_rules: { version: string; status: string }; approvals: Dict<string>; primary_view: 'correlated' | 'individual'
    redaction: string; data_class: string
    redaction_coverage?: { entity_exports: Record<string, number | null>; zta_result_text_withheld: boolean
      free_text_limitations?: { entity: string; objects_in_tenant: number | null }[]; complete?: boolean }
  }
  overview: {
    tests_total: number; log_only_tests: number; by_status: Dict; by_evidence_state: Dict
    evaluated_by_pillar: Dict; reconciliation_passed: boolean; baseline_validation_passed: boolean
    control_results: Dict; applicability: Dict; applicability_reasons: Dict; assurance: Dict
    rollup: { domains: Dict<DomainRollup>; D14: Record<string, unknown> & { results: Dict; assessment_coverage: number;
      deviation_rate_of_assessed: number; mandatory_controls: number; mandatory_deviations: number;
      mandatory_not_assessed: number; domains_with_no_assessed_control: string[]; controls_total: number; assessed_controls: number } }
    tenant_scale: Dict<number | null>; coverage: { complete: boolean; by_home: Dict }
    catalogue_drift: { has_version_drift: boolean; catalogue_tests_missing_from_export: string[]
      export_tests_unknown_to_catalogue: { evaluated: string[]; not_evaluated: string[] }
      promoted_to_direct: { control: string; test: string }[] }
    licence_inference: { basis: string; skipped_not_licensed: Dict }
  }
  domains: Dict<DomainRollup>
  pillars?: Dict<PillarRollup> | null   // catalogue 0.3.0+; absent in older datasets
  controls: Control[]
  prioritisation: { individual: RankingView; correlated: RankingView }
  correlation: { groups: CorrelationGroup[]; corroborations: { control: string; source_test: string; evidence_rows: string[] }[];
    redundant_controls: Dict<{ explained_by_controls: string[] }> }
  evidence_quality: { rules_version: string; summary: { by_basis: Dict; by_rule: Dict }
    conflicts: { topic: string; description: string; passed_tests: string[]; failed_tests: string[]; explanation: string }[]
    needs_review: string[]; tests: TestRow[]
    evidence_gaps: { control_id: string; control_name: string; domain: string; tier: string; result: string;
      how_to_assess: { zta_reason: string; tests: string[] }[] }[] }
  tests: TestRow[]
  compatibility: {
    profile: string; compatible: boolean; validated_zta_versions: string[]
    profile_selection: { method: string; zta_version: string; version_supported: boolean }
    warnings: { code: string; message: string; test_ids?: string[]; count?: number }[]
    missing_optional_sections: string[]; unknown_report_sections: string[]; logs: Dict<number | boolean>
  } | null
  output_hash: string
}
