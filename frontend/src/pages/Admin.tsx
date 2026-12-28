import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { fetchJobLogs, fetchJobs, queueWikidata, uploadCsv } from "../api";

export function Admin() {
  const queryClient = useQueryClient();
  const [selectedJob, setSelectedJob] = useState<string | null>(null);
  const jobs = useQuery({ queryKey: ["jobs"], queryFn: fetchJobs, refetchInterval: 3000 });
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
    mutationFn: () => queueWikidata(5),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["jobs"] }),
  });

  return (
    <main className="mx-auto max-w-[1200px] px-6 py-10">
      <h1 className="text-[44px] leading-[1.3] tracking-[-0.66px]">Ingestion</h1>
      <p className="mt-3 max-w-2xl text-slate">
        Jobs are queued here. The worker has to be running or they will sit in queued.
      </p>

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
            Loads a short list of known Wikidata organisations through the public API.
          </p>
          <button
            type="button"
            onClick={() => wikiMutation.mutate()}
            disabled={wikiMutation.isPending}
            className="mt-4 rounded-full bg-ink px-5 py-2.5 text-[16px] text-paper disabled:opacity-60"
          >
            {wikiMutation.isPending ? "Queueing…" : "Queue 5 records"}
          </button>
          {wikiMutation.error ? (
            <p className="mt-3 text-[15px] text-ink">
              {wikiMutation.error instanceof Error ? wikiMutation.error.message : "Could not queue job"}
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
            </tr>
          </thead>
          <tbody>
            {jobs.data && jobs.data.length === 0 ? (
              <tr>
                <td className="px-5 py-4 text-slate" colSpan={4}>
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
    </main>
  );
}
