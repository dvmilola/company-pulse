export type User = {
  id: string;
  email: string;
  role: string;
  account_status: string;
};

export type TokenResponse = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user: User;
};

export type CompanyListItem = {
  id: string;
  canonical_name: string;
  primary_domain: string | null;
  country_code: string | null;
  company_status: string | null;
  entity_type: string;
  updated_at: string;
};

export type CompanyPage = {
  items: CompanyListItem[];
  total: number;
  page: number;
  page_size: number;
};

export type CompanyDetail = {
  id: string;
  canonical_name: string;
  normalized_name: string;
  description: string | null;
  website_url: string | null;
  primary_domain: string | null;
  country_code: string | null;
  headquarters_location: string | null;
  founded_year: number | null;
  company_status: string | null;
  entity_type: string;
  created_at: string;
  updated_at: string;
  identifiers: { identifier_type: string; identifier_value: string; verified_status: string }[];
  domains: { domain: string; verification_status: string }[];
  industries: { taxonomy: string; industry_name: string; assignment_method: string }[];
  aliases: { alias: string; normalized_alias: string }[];
  products: { product_name: string; assignment_method: string }[];
  technologies: { technology_name: string; assignment_method: string }[];
  relationships: {
    relationship_type: string;
    related_lei: string;
    related_company_id: string | null;
  }[];
};

export type SourceRecord = {
  id: string;
  source_name: string;
  external_id: string;
  collected_at: string;
  payload_hash: string;
  normalized_payload: Record<string, unknown> | null;
};

export type IngestionJob = {
  id: string;
  source_id: string;
  job_type: string;
  status: string;
  started_at: string | null;
  completed_at: string | null;
  records_processed: number;
  records_failed: number;
  retry_count: number;
  error_summary: string | null;
  created_at: string;
};

export type IngestionLog = {
  id: string;
  severity: string;
  message: string;
  extra: Record<string, unknown> | null;
  created_at: string;
};

export type IngestionMetrics = {
  companies_total: number;
  companies_by_source: Record<string, number>;
  companies_by_entity_type: Record<string, number>;
  companies_by_country: Record<string, number>;
  percent_with_source_record: number;
  percent_with_domain: number;
  percent_with_country: number;
  percent_with_industry: number;
  percent_with_description: number;
  percent_domains_unverified: number;
  pending_duplicates: number;
  jobs_failed: number;
  jobs_with_retries: number;
  discovery_runs: number;
  note: string;
};

export type DiscoveryRun = {
  id: string;
  source_name: string;
  job_type: string;
  status: string;
  scope: Record<string, unknown>;
  cursor_state: Record<string, unknown>;
  max_records: number;
  examined: number;
  eligible: number;
  staged: number;
  queued_for_ingest: number;
  ingested: number;
  skipped: number;
  failed: number;
  result_counts: Record<string, unknown>;
  pinned_file_version: string | null;
  prior_source_file_id: string | null;
  error_summary: string | null;
  created_at: string;
  updated_at: string;
};

export type GleifGoldenCopy = {
  id: string;
  version_label: string;
  source_url: string | null;
  checksum_sha256: string;
  downloaded_at: string;
  licence: string;
  byte_size: number;
  local_path: string;
};

export type DuplicateCandidate = {
  id: string;
  left_company_id: string;
  right_company_id: string;
  left_name: string;
  right_name: string;
  reason: string;
  evidence: Record<string, unknown> | null;
  status: string;
  created_at: string;
};
