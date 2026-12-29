import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  acceptDuplicate,
  createDiscoveryRun,
  fetchDiscoveryRuns,
  fetchDuplicates,
  fetchGleifVersions,
  fetchJobLogs,
  fetchSecVersions,
  fetchJobs,
  fetchMetrics,
  ingestDiscoveryRun,
  pauseDiscoveryRun,
  queueCompaniesHouse,
  queueGithub,
  queueWikidata,
  registerGleifCopy,
  registerSecCopy,
  rejectDuplicate,
  resumeDiscoveryRun,
  retryJob,
  uploadCsv,
} from "../api";

export function Admin() {
  const queryClient = useQueryClient();
  const [selectedJob, setSelectedJob] = useState<string | null>(null);
  const [countryScope, setCountryScope] = useState("");
  const [gleifPath, setGleifPath] = useState("");
  const [gleifVersionId, setGleifVersionId] = useState("");
  const [gleifPriorVersionId, setGleifPriorVersionId] = useState("");
  const [secPath, setSecPath] = useState("");
  const [secVersionId, setSecVersionId] = useState("");
  const [duplicateReason, setDuplicateReason] = useState("");
  const jobs = useQuery({ queryKey: ["jobs"], queryFn: fetchJobs, refetchInterval: 3000 });
  const metrics = useQuery({ queryKey: ["metrics"], queryFn: fetchMetrics, refetchInterval: 5000 });
  const runs = useQuery({
    queryKey: ["discovery-runs"],
    queryFn: fetchDiscoveryRuns,
    refetchInterval: 3000,
  });
  const gleifVersions = useQuery({
    queryKey: ["gleif-versions"],
    queryFn: fetchGleifVersions,
  });
  const secVersions = useQuery({
    queryKey: ["sec-versions"],
    queryFn: fetchSecVersions,
  });
  const duplicates = useQuery({
    queryKey: ["duplicates", duplicateReason],
    queryFn: () => fetchDuplicates("pending", duplicateReason || undefined),
    refetchInterval: 5000,
  });
  const logs = useQuery({
    queryKey: ["job-logs", selectedJob],
    queryFn: () => fetchJobLogs(selectedJob!),
    enabled: Boolean(selectedJob),
    refetchInterval: 3000,
  });

  const csvMutation = useMutation({
    mutationFn: uploadCsv,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["jobs"] }),
  });
  const wikiMutation = useMutation({
    mutationFn: () => queueWikidata(25),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["jobs"] }),
  });
  const githubMutation = useMutation({
    mutationFn: () => queueGithub(10),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["jobs"] }),
  });
  const chMutation = useMutation({
    mutationFn: () => queueCompaniesHouse(20),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["jobs"] }),
  });
  const acceptMutation = useMutation({
    mutationFn: ({ id, keepCompanyId }: { id: string; keepCompanyId: string }) =>
      acceptDuplicate(id, keepCompanyId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["duplicates"] }),
  });
  const rejectMutation = useMutation({
    mutationFn: rejectDuplicate,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["duplicates"] }),
  });
  const retryMutation = useMutation({
    mutationFn: retryJob,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      queryClient.invalidateQueries({ queryKey: ["metrics"] });
    },
  });
  const invalidateRuns = () => {
    queryClient.invalidateQueries({ queryKey: ["discovery-runs"] });
    queryClient.invalidateQueries({ queryKey: ["jobs"] });
  };
  const startRun = useMutation({
    mutationFn: () =>
      createDiscoveryRun({
        source: "wikidata",
        entity_class: "operating_company",
        country_codes: countryScope
          .split(",")
          .map((code) => code.trim().toUpperCase())
          .filter(Boolean),
        max_records: 25,
      }),
    onSuccess: invalidateRuns,
  });
  const registerGleif = useMutation({
    mutationFn: () => registerGleifCopy({ local_path: gleifPath.trim() }),
    onSuccess: (version) => {
      setGleifVersionId(version.id);
      queryClient.invalidateQueries({ queryKey: ["gleif-versions"] });
    },
  });
  const selectedGleifVersion = gleifVersionId || gleifVersions.data?.[0]?.id || "";
  const startGleifRun = useMutation({
    mutationFn: () =>
      createDiscoveryRun({
        source: "gleif",
        entity_class: "legal_entity",
        golden_copy_version_id: selectedGleifVersion,
        prior_golden_copy_version_id: gleifPriorVersionId || undefined,
        max_records: 100000,
        page_size: 200,
      }),
    onSuccess: invalidateRuns,
  });
  const registerSec = useMutation({
    mutationFn: () => registerSecCopy({ local_path: secPath.trim() }),
    onSuccess: (version) => {
      setSecVersionId(version.id);
      queryClient.invalidateQueries({ queryKey: ["sec-versions"] });
    },
  });
  const selectedSecVersion = secVersionId || secVersions.data?.[0]?.id || "";
  const startSecRun = useMutation({
    mutationFn: () =>
      createDiscoveryRun({
        source: "sec_edgar",
        entity_class: "operating_company",
        bulk_file_id: selectedSecVersion,
        max_records: 5000,
        page_size: 200,
      }),
    onSuccess: invalidateRuns,
  });
  const pauseRun = useMutation({ mutationFn: pauseDiscoveryRun, onSuccess: invalidateRuns });
  const resumeRun = useMutation({ mutationFn: resumeDiscoveryRun, onSuccess: invalidateRuns });
  const ingestRun = useMutation({
    mutationFn: (id: string) => {
      const run = runs.data?.find((item) => item.id === id);
      return ingestDiscoveryRun(id, run?.source_name === "gleif" || run?.source_name === "sec_edgar" ? 50 : 10);
    },
    onSuccess: invalidateRuns,
  });

  return (
    <main className="mx-auto max-w-[1200px] px-6 py-10">
      <h1 className="text-[44px] leading-[1.3] tracking-[-0.66px]">Ingestion</h1>
      <p className="mt-3 max-w-2xl text-slate">
        Jobs are queued here. The worker has to be running or they will sit in queued. A
        second worker is another <code>python -m app.workers</code> process; jobs are
        claimed with SKIP LOCKED so two processes do not take the same job.
      </p>
      {metrics.data ? (
        <section className="mt-8 rounded-[24px] bg-mist p-6">
          <h2 className="text-[26px] tracking-[-0.23px]">Imported data</h2>
          <p className="mt-2 text-[15px] text-slate">{metrics.data.note}</p>
          <dl className="mt-4 grid gap-4 text-[15px] md:grid-cols-4">
            <div>
              <dt className="text-ash">Companies stored</dt>
              <dd>{metrics.data.companies_total}</dd>
            </div>
            <div>
              <dt className="text-ash">With domain</dt>
              <dd>{metrics.data.percent_with_domain}%</dd>
            </div>
            <div>
              <dt className="text-ash">Pending duplicates</dt>
              <dd>{metrics.data.pending_duplicates}</dd>
            </div>
            <div>
              <dt className="text-ash">Failed jobs</dt>
              <dd>{metrics.data.jobs_failed}</dd>
            </div>
          </dl>
          <p className="mt-4 text-[14px] text-ash">
            By entity type:{" "}
            {Object.entries(metrics.data.companies_by_entity_type)
              .map(([key, value]) => `${key} ${value}`)
              .join(" · ") || "none yet"}
          </p>
        </section>
      ) : null}

      <section className="mt-8 rounded-[24px] bg-mist p-6">
        <h2 className="text-[26px] tracking-[-0.23px]">Discovery runs</h2>
        <p className="mt-2 max-w-2xl text-[15px] text-slate">
          A run has its own cursor. Pause and resume stay on the last Wikidata id or Golden Copy
          row, not a global offset. Wikidata runs do not count toward 5,000 legal entities.
        </p>
        <div className="mt-6 rounded-[20px] bg-paper p-4">
          <h3 className="text-[18px]">GLEIF legal entities</h3>
          <p className="mt-2 max-w-2xl text-[15px] text-slate">
            Pin a Golden Copy that is already on this machine, then stage up to 100,000 legal
            entities. Optionally pick a prior pin: unchanged LEIs are skipped, changed LEIs are
            restaged, and LEIs missing from the new file are not deleted. CompanyPulse does
            not download the full GLEIF file here. These rows stay legal entities; they are
            not operating companies. Regional targets scale with the run cap. Africa remains a
            target, not a floor.
          </p>
          <div className="mt-4 flex flex-wrap items-end gap-3">
            <label className="text-[15px]">
              <span className="mb-1 block text-ash">Local Golden Copy path</span>
              <input
                value={gleifPath}
                onChange={(event) => setGleifPath(event.target.value)}
                placeholder="/data/bulk/lei-golden-copy.csv"
                className="min-w-[280px] rounded-[16px] border border-line bg-paper px-4 py-2 text-[15px]"
              />
            </label>
            <button
              type="button"
              onClick={() => registerGleif.mutate()}
              disabled={registerGleif.isPending || !gleifPath.trim()}
              className="rounded-full border border-ink px-5 py-2.5 text-[16px] disabled:opacity-60"
            >
              {registerGleif.isPending ? "Pinning…" : "Pin Golden Copy"}
            </button>
          </div>
          {(gleifVersions.data ?? []).length > 0 ? (
            <>
              <label className="mt-4 block text-[15px]">
                <span className="mb-1 block text-ash">Pinned version</span>
                <select
                  value={selectedGleifVersion}
                  onChange={(event) => {
                    setGleifVersionId(event.target.value);
                    if (gleifPriorVersionId === event.target.value) {
                      setGleifPriorVersionId("");
                    }
                  }}
                  className="rounded-[16px] border border-line bg-paper px-4 py-2 text-[15px]"
                >
                  <option value="">Select a version</option>
                  {(gleifVersions.data ?? []).map((version) => (
                    <option key={version.id} value={version.id}>
                      {version.version_label} · {version.checksum_sha256.slice(0, 12)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="mt-4 block text-[15px]">
                <span className="mb-1 block text-ash">Prior version (delta, optional)</span>
                <select
                  value={gleifPriorVersionId}
                  onChange={(event) => setGleifPriorVersionId(event.target.value)}
                  className="rounded-[16px] border border-line bg-paper px-4 py-2 text-[15px]"
                >
                  <option value="">None — stage from this pin</option>
                  {(gleifVersions.data ?? [])
                    .filter((version) => version.id !== selectedGleifVersion)
                    .map((version) => (
                      <option key={version.id} value={version.id}>
                        {version.version_label} · {version.checksum_sha256.slice(0, 12)}
                      </option>
                    ))}
                </select>
              </label>
            </>
          ) : null}
          <button
            type="button"
            onClick={() => startGleifRun.mutate()}
            disabled={startGleifRun.isPending || !selectedGleifVersion}
            className="mt-4 rounded-full bg-ink px-5 py-2.5 text-[16px] text-paper disabled:opacity-60"
          >
            {startGleifRun.isPending
              ? "Starting…"
              : gleifPriorVersionId
                ? "Start GLEIF delta (100,000 legal entities)"
                : "Start GLEIF run (100,000 legal entities)"}
          </button>
          {registerGleif.error || startGleifRun.error ? (
            <p className="mt-3 text-[15px] text-ink">
              {(registerGleif.error instanceof Error && registerGleif.error.message) ||
                (startGleifRun.error instanceof Error && startGleifRun.error.message) ||
                "Could not start GLEIF run"}
            </p>
          ) : null}
        </div>
        <div className="mt-6 rounded-[20px] bg-paper p-4">
          <h3 className="text-[18px]">SEC EDGAR issuers</h3>
          <p className="mt-2 max-w-2xl text-[15px] text-slate">
            Pin a local submissions zip. This is US public issuers, not a census of US companies.
            Rows are operating companies. CompanyPulse does not download submissions.zip here.
          </p>
          <div className="mt-4 flex flex-wrap items-end gap-3">
            <label className="text-[15px]">
              <span className="mb-1 block text-ash">Local submissions path</span>
              <input
                value={secPath}
                onChange={(event) => setSecPath(event.target.value)}
                placeholder="/data/bulk/submissions.zip"
                className="min-w-[280px] rounded-[16px] border border-line bg-paper px-4 py-2 text-[15px]"
              />
            </label>
            <button
              type="button"
              onClick={() => registerSec.mutate()}
              disabled={registerSec.isPending || !secPath.trim()}
              className="rounded-full border border-ink px-5 py-2.5 text-[16px] disabled:opacity-60"
            >
              {registerSec.isPending ? "Pinning…" : "Pin submissions file"}
            </button>
          </div>
          {(secVersions.data ?? []).length > 0 ? (
            <label className="mt-4 block text-[15px]">
              <span className="mb-1 block text-ash">Pinned version</span>
              <select
                value={selectedSecVersion}
                onChange={(event) => setSecVersionId(event.target.value)}
                className="rounded-[16px] border border-line bg-paper px-4 py-2 text-[15px]"
              >
                <option value="">Select a version</option>
                {(secVersions.data ?? []).map((version) => (
                  <option key={version.id} value={version.id}>
                    {version.version_label} · {version.checksum_sha256.slice(0, 12)}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          <button
            type="button"
            onClick={() => startSecRun.mutate()}
            disabled={startSecRun.isPending || !selectedSecVersion}
            className="mt-4 rounded-full bg-ink px-5 py-2.5 text-[16px] text-paper disabled:opacity-60"
          >
            {startSecRun.isPending ? "Starting…" : "Start SEC run"}
          </button>
          {registerSec.error || startSecRun.error ? (
            <p className="mt-3 text-[15px] text-ink">
              {(registerSec.error instanceof Error && registerSec.error.message) ||
                (startSecRun.error instanceof Error && startSecRun.error.message) ||
                "Could not start SEC run"}
            </p>
          ) : null}
        </div>
        <div className="mt-4 flex flex-wrap items-end gap-3">
          <label className="text-[15px]">
            <span className="mb-1 block text-ash">Country codes</span>
            <input
              value={countryScope}
              onChange={(event) => setCountryScope(event.target.value)}
              placeholder="NG, KE, GB"
              className="rounded-[16px] border border-line bg-paper px-4 py-2 text-[15px]"
            />
          </label>
          <button
            type="button"
            onClick={() => startRun.mutate()}
            disabled={startRun.isPending}
            className="rounded-full bg-ink px-5 py-2.5 text-[16px] text-paper disabled:opacity-60"
          >
            {startRun.isPending ? "Starting…" : "Start Wikidata run"}
          </button>
        </div>
        {startRun.error ? (
          <p className="mt-3 text-[15px] text-ink">
            {startRun.error instanceof Error ? startRun.error.message : "Could not start run"}
          </p>
        ) : null}
        <div className="mt-6 space-y-3">
          {(runs.data ?? []).map((run) => (
            <article key={run.id} className="rounded-[20px] bg-paper p-4">
              <p className="text-[16px]">
                {run.source_name} · {run.status} · staged {run.staged} / {run.max_records}
                {run.pinned_file_version ? ` · ${run.pinned_file_version}` : ""}
              </p>
              <p className="mt-1 text-[14px] text-ash">
                examined {run.examined} · ingested {run.ingested} · skipped {run.skipped} · failed{" "}
                {run.failed}
              </p>
              <p className="mt-1 text-[14px] text-ash">
                new canonical {String(run.result_counts.new_canonical ?? 0)} · linked{" "}
                {String(run.result_counts.linked_source_records ?? 0)}
                {run.prior_source_file_id ? " · delta" : ""}
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                {run.status !== "paused" && run.status !== "completed" && run.status !== "failed" ? (
                  <button
                    type="button"
                    className="rounded-full border border-ink px-3 py-1 text-[14px]"
                    onClick={() => pauseRun.mutate(run.id)}
                  >
                    Pause
                  </button>
                ) : null}
                {run.status === "paused" ? (
                  <button
                    type="button"
                    className="rounded-full border border-ink px-3 py-1 text-[14px]"
                    onClick={() => resumeRun.mutate(run.id)}
                  >
                    Resume
                  </button>
                ) : null}
                <button
                  type="button"
                  className="rounded-full bg-ink px-3 py-1 text-[14px] text-paper"
                  onClick={() => ingestRun.mutate(run.id)}
                >
                  {run.source_name === "gleif" || run.source_name === "sec_edgar"
                    ? "Ingest next 50"
                    : "Ingest next 10"}
                </button>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="mt-8 grid gap-6 md:grid-cols-2">
        <article className="rounded-[24px] bg-mist p-6">
          <h2 className="text-[26px] tracking-[-0.23px]">CSV import</h2>
          <p className="mt-2 text-[15px] text-slate">UTF-8 .csv, up to 5 MB.</p>
          <input
            className="mt-4 block w-full text-[15px]"
            type="file"
            accept=".csv,text/csv"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) csvMutation.mutate(file);
            }}
          />
          {csvMutation.error ? (
            <p className="mt-3 text-[15px] text-ink">
              {csvMutation.error instanceof Error ? csvMutation.error.message : "Upload failed"}
            </p>
          ) : null}
        </article>
        <article className="rounded-[24px] bg-mist p-6">
          <h2 className="text-[26px] tracking-[-0.23px]">Wikidata seed</h2>
          <p className="mt-2 text-[15px] text-slate">
            Discovers organisation pages from Wikidata SPARQL, or name search if SPARQL times out. Resume is stored as a cursor.
          </p>
          <button
            type="button"
            onClick={() => wikiMutation.mutate()}
            disabled={wikiMutation.isPending}
            className="mt-4 rounded-full bg-ink px-5 py-2.5 text-[16px] text-paper disabled:opacity-60"
          >
            {wikiMutation.isPending ? "Queueing…" : "Queue 25 records"}
          </button>
          {wikiMutation.error ? (
            <p className="mt-3 text-[15px] text-ink">
              {wikiMutation.error instanceof Error ? wikiMutation.error.message : "Could not queue job"}
            </p>
          ) : null}
        </article>
        <article className="rounded-[24px] bg-mist p-6">
          <h2 className="text-[26px] tracking-[-0.23px]">GitHub organisations</h2>
          <p className="mt-2 text-[15px] text-slate">
            Public org search on the GitHub API. This is not a complete company list. Optional GITHUB_TOKEN raises the rate limit.
          </p>
          <button
            type="button"
            onClick={() => githubMutation.mutate()}
            disabled={githubMutation.isPending}
            className="mt-4 rounded-full bg-ink px-5 py-2.5 text-[16px] text-paper disabled:opacity-60"
          >
            {githubMutation.isPending ? "Queueing…" : "Queue 10 orgs"}
          </button>
          {githubMutation.error ? (
            <p className="mt-3 text-[15px] text-ink">
              {githubMutation.error instanceof Error ? githubMutation.error.message : "Could not queue job"}
            </p>
          ) : null}
        </article>
        <article className="rounded-[24px] bg-mist p-6">
          <h2 className="text-[26px] tracking-[-0.23px]">Companies House</h2>
          <p className="mt-2 text-[15px] text-slate">
            UK register only. Needs COMPANIES_HOUSE_API_KEY. Website, products, and technologies stay empty unless the register has them.
          </p>
          <button
            type="button"
            onClick={() => chMutation.mutate()}
            disabled={chMutation.isPending}
            className="mt-4 rounded-full bg-ink px-5 py-2.5 text-[16px] text-paper disabled:opacity-60"
          >
            {chMutation.isPending ? "Queueing…" : "Queue 20 companies"}
          </button>
          {chMutation.error ? (
            <p className="mt-3 text-[15px] text-ink">
              {chMutation.error instanceof Error ? chMutation.error.message : "Could not queue job"}
            </p>
          ) : null}
        </article>
      </section>

      <section className="mt-8 overflow-x-auto rounded-[20px] bg-paper shadow-[var(--shadow-float)]">
        <table className="w-full text-left text-[15px]">
          <thead className="bg-mist text-ash">
            <tr>
              <th className="px-5 py-3 font-normal">Type</th>
              <th className="px-5 py-3 font-normal">Status</th>
              <th className="px-5 py-3 font-normal">Processed</th>
              <th className="px-5 py-3 font-normal">Failed</th>
              <th className="px-5 py-3 font-normal">Retries</th>
              <th className="px-5 py-3 font-normal"></th>
            </tr>
            </thead>
            <tbody>
            {jobs.data && jobs.data.length === 0 ? (
              <tr>
                <td className="px-5 py-4 text-slate" colSpan={6}>
                  No jobs yet.
                </td>
              </tr>
            ) : null}
            {(jobs.data ?? []).map((job) => (
              <tr
                key={job.id}
                className="cursor-pointer border-t border-line"
                onClick={() => setSelectedJob(job.id)}
              >
                <td className="px-5 py-4">{job.job_type}</td>
                <td className="px-5 py-4">{job.status}</td>
                <td className="px-5 py-4">{job.records_processed}</td>
                <td className="px-5 py-4">{job.records_failed}</td>
                <td className="px-5 py-4">{job.retry_count}</td>
                <td className="px-5 py-4">
                  {job.status === "failed" ? (
                    <button
                      type="button"
                      className="rounded-full border border-ink px-3 py-1 text-[14px]"
                      onClick={(event) => {
                        event.stopPropagation();
                        retryMutation.mutate(job.id);
                      }}
                    >
                      Retry
                    </button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {selectedJob ? (
        <section className="mt-6 rounded-[24px] bg-mist p-6">
          <h2 className="text-[26px] tracking-[-0.23px]">Job logs</h2>
          <ul className="mt-4 space-y-2 text-[15px]">
            {(logs.data ?? []).map((entry) => (
              <li key={entry.id}>
                <span className="text-ash">{entry.severity}</span> {entry.message}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section className="mt-10">
        <h2 className="text-[26px] tracking-[-0.23px]">Duplicate review</h2>
        <p className="mt-2 max-w-2xl text-[15px] text-slate">
          Similar names stay as separate companies until an admin accepts a candidate. Accepting moves source records onto the company you keep. Filtering does not merge anything.
        </p>
        <label className="mt-4 block text-[15px]">
          <span className="mb-1 block text-ash">Reason</span>
          <select
            value={duplicateReason}
            onChange={(event) => setDuplicateReason(event.target.value)}
            className="rounded-[16px] border border-line bg-paper px-4 py-2 text-[15px]"
          >
            <option value="">All pending</option>
            <option value="name_and_country">name_and_country</option>
            <option value="alias_and_country">alias_and_country</option>
            <option value="verified_domain">verified_domain</option>
          </select>
        </label>
        <div className="mt-6 space-y-4">
          {duplicates.data && duplicates.data.length === 0 ? (
            <p className="text-[15px] text-slate">No pending candidates.</p>
          ) : null}
          {(duplicates.data ?? []).map((item) => (
            <article key={item.id} className="rounded-[24px] bg-mist p-6">
              <p className="text-[16px]">
                {item.left_name} · {item.right_name}
              </p>
              <p className="mt-1 text-[14px] text-ash">{item.reason}</p>
              <div className="mt-4 flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() =>
                    acceptMutation.mutate({ id: item.id, keepCompanyId: item.left_company_id })
                  }
                  className="rounded-full border border-ink px-4 py-1.5 text-[15px]"
                >
                  Keep {item.left_name}
                </button>
                <button
                  type="button"
                  onClick={() =>
                    acceptMutation.mutate({ id: item.id, keepCompanyId: item.right_company_id })
                  }
                  className="rounded-full border border-ink px-4 py-1.5 text-[15px]"
                >
                  Keep {item.right_name}
                </button>
                <button
                  type="button"
                  onClick={() => rejectMutation.mutate(item.id)}
                  className="rounded-full bg-ink px-4 py-1.5 text-[15px] text-paper"
                >
                  Reject
                </button>
              </div>
            </article>
          ))}
        </div>
      </section>
    </main>
  );
}
