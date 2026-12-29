import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { searchCompanies } from "../api";

export function Companies() {
  const [draft, setDraft] = useState("");
  const [q, setQ] = useState("");
  const [country, setCountry] = useState("");
  const [industry, setIndustry] = useState("");
  const [product, setProduct] = useState("");
  const [technology, setTechnology] = useState("");
  const [entityType, setEntityType] = useState("");
  const [page, setPage] = useState(1);

  const query = useQuery({
    queryKey: ["companies", q, country, industry, product, technology, entityType, page],
    queryFn: () =>
      searchCompanies({ q, country, industry, product, technology, entity_type: entityType, page }),
  });

  function onSearch(event: FormEvent) {
    event.preventDefault();
    setPage(1);
    setQ(draft.trim());
  }

  const totalPages = query.data ? Math.max(1, Math.ceil(query.data.total / query.data.page_size)) : 1;

  return (
    <main className="mx-auto max-w-[1200px] px-6 py-10">
      <h1 className="text-[44px] leading-[1.3] tracking-[-0.66px]">Companies</h1>
      <p className="mt-3 max-w-2xl text-slate">
        Search imported records by name, alias, or domain. This is not a global company
        census. Filters only match values stored from sources.
      </p>

      <form onSubmit={onSearch} className="mt-8 grid gap-3 md:grid-cols-[1fr_repeat(5,minmax(0,140px))_auto]">
        <input
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          placeholder="Search companies…"
          className="rounded-[16px] border border-line bg-paper px-4 py-3 text-[16px] outline-none placeholder:text-smoke"
        />
        <input
          value={country}
          onChange={(event) => {
            setCountry(event.target.value.toUpperCase());
            setPage(1);
          }}
          placeholder="Country"
          maxLength={2}
          className="rounded-[16px] border border-line px-4 py-3 text-[16px] outline-none placeholder:text-smoke"
        />
        <input
          value={industry}
          onChange={(event) => {
            setIndustry(event.target.value);
            setPage(1);
          }}
          placeholder="Industry"
          className="rounded-[16px] border border-line px-4 py-3 text-[16px] outline-none placeholder:text-smoke"
        />
        <input
          value={product}
          onChange={(event) => {
            setProduct(event.target.value);
            setPage(1);
          }}
          placeholder="Product"
          className="rounded-[16px] border border-line px-4 py-3 text-[16px] outline-none placeholder:text-smoke"
        />
        <input
          value={technology}
          onChange={(event) => {
            setTechnology(event.target.value);
            setPage(1);
          }}
          placeholder="Technology"
          className="rounded-[16px] border border-line px-4 py-3 text-[16px] outline-none placeholder:text-smoke"
        />
        <select
          value={entityType}
          onChange={(event) => {
            setEntityType(event.target.value);
            setPage(1);
          }}
          className="rounded-[16px] border border-line px-3 py-3 text-[16px] outline-none"
        >
          <option value="">Any type</option>
          <option value="legal_entity">Legal entity</option>
          <option value="operating_company">Operating company</option>
          <option value="technology_organisation">Technology org</option>
          <option value="unknown">Unknown</option>
        </select>
        <button type="submit" className="rounded-full bg-ink px-5 py-3 text-[16px] text-paper">
          Search
        </button>
      </form>

      <section className="mt-8 overflow-x-auto rounded-[20px] bg-paper shadow-[var(--shadow-float)]">
        {query.isLoading ? <p className="p-6 text-slate">Loading companies…</p> : null}
        {query.error ? (
          <p className="p-6 text-ink">
            {query.error instanceof Error ? query.error.message : "Could not load companies"}
          </p>
        ) : null}
        {query.data && query.data.items.length === 0 ? (
          <p className="p-6 text-slate">No companies match this search.</p>
        ) : null}
        {query.data && query.data.items.length > 0 ? (
          <table className="w-full text-left text-[15px]">
            <thead className="bg-mist text-ash">
              <tr>
                <th className="px-5 py-3 font-normal">Name</th>
                <th className="px-5 py-3 font-normal">Domain</th>
                <th className="px-5 py-3 font-normal">Country</th>
                <th className="px-5 py-3 font-normal">Type</th>
                <th className="px-5 py-3 font-normal">Status</th>
              </tr>
            </thead>
            <tbody>
              {query.data.items.map((company) => (
                <tr key={company.id} className="border-t border-line">
                  <td className="px-5 py-4">
                    <Link to={`/companies/${company.id}`} className="hover:underline">
                      {company.canonical_name}
                    </Link>
                  </td>
                  <td className="px-5 py-4 text-slate">{company.primary_domain ?? "—"}</td>
                  <td className="px-5 py-4 text-slate">{company.country_code ?? "—"}</td>
                  <td className="px-5 py-4 text-slate">{company.entity_type}</td>
                  <td className="px-5 py-4 text-slate">{company.company_status ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
      </section>

      <div className="mt-6 flex items-center justify-between text-[15px] text-slate">
        <span>
          {query.data ? `${query.data.total} companies` : ""}
        </span>
        <div className="flex gap-3">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage((value) => value - 1)}
            className="rounded-full border border-ink px-4 py-1.5 text-ink disabled:opacity-40"
          >
            Previous
          </button>
          <button
            type="button"
            disabled={page >= totalPages}
            onClick={() => setPage((value) => value + 1)}
            className="rounded-full border border-ink px-4 py-1.5 text-ink disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>
    </main>
  );
}
