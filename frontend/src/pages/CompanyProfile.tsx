import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { fetchCompany, fetchCompanySources } from "../api";

function Field({ label, value }: { label: string; value: string | number | null }) {
  return (
    <div>
      <p className="text-[14px] text-ash">{label}</p>
      <p className="mt-1 text-[17px]">{value ?? "Not in the sources we have"}</p>
    </div>
  );
}

export function CompanyProfile() {
  const { companyId } = useParams();
  const company = useQuery({
    queryKey: ["company", companyId],
    queryFn: () => fetchCompany(companyId!),
    enabled: Boolean(companyId),
  });
  const sources = useQuery({
    queryKey: ["company-sources", companyId],
    queryFn: () => fetchCompanySources(companyId!),
    enabled: Boolean(companyId),
  });

  if (company.isLoading) {
    return <p className="mx-auto max-w-[1200px] px-6 py-10 text-slate">Loading profile…</p>;
  }
  if (company.error || !company.data) {
    return (
      <p className="mx-auto max-w-[1200px] px-6 py-10 text-ink">
        {company.error instanceof Error ? company.error.message : "Company not found"}
      </p>
    );
  }

  const profile = company.data;

  return (
    <main className="mx-auto max-w-[1200px] px-6 py-10">
      <Link to="/companies" className="text-[16px] hover:underline">
        ← Companies
      </Link>
      <h1 className="mt-6 text-[44px] leading-[1.3] tracking-[-0.66px]">{profile.canonical_name}</h1>
      <p className="mt-3 max-w-3xl text-slate">
        {profile.description ?? "No description in the sources we have."}
      </p>

      <section className="mt-10 grid gap-6 rounded-[24px] bg-mist p-6 md:grid-cols-3">
        <Field label="Domain" value={profile.primary_domain} />
        <Field label="Country" value={profile.country_code} />
        <Field label="Entity type" value={profile.entity_type} />
        <Field label="Status" value={profile.company_status} />
        <Field label="Founded" value={profile.founded_year} />
        <Field label="Headquarters" value={profile.headquarters_location} />
        <Field label="Website" value={profile.website_url} />
      </section>

      <section className="mt-8 grid gap-6 md:grid-cols-2">
        <article className="rounded-[24px] bg-mist p-6">
          <h2 className="text-[26px] tracking-[-0.23px]">Identifiers</h2>
          <ul className="mt-4 space-y-2 text-[15px]">
            {profile.identifiers.length === 0 ? (
              <li className="text-slate">None recorded</li>
            ) : (
              profile.identifiers.map((item) => (
                <li key={`${item.identifier_type}-${item.identifier_value}`}>
                  {item.identifier_type}: {item.identifier_value}
                </li>
              ))
            )}
          </ul>
        </article>
        <article className="rounded-[24px] bg-mist p-6">
          <h2 className="text-[26px] tracking-[-0.23px]">Aliases</h2>
          <ul className="mt-4 space-y-2 text-[15px]">
            {profile.aliases.length === 0 ? (
              <li className="text-slate">None recorded</li>
            ) : (
              profile.aliases.map((item) => (
                <li key={item.normalized_alias}>{item.alias}</li>
              ))
            )}
          </ul>
        </article>
        <article className="rounded-[24px] bg-mist p-6">
          <h2 className="text-[26px] tracking-[-0.23px]">Industries</h2>
          <ul className="mt-4 space-y-2 text-[15px]">
            {profile.industries.length === 0 ? (
              <li className="text-slate">None recorded</li>
            ) : (
              profile.industries.map((item) => (
                <li key={`${item.taxonomy}-${item.industry_name}`}>
                  {item.industry_name}
                  <span className="text-ash"> · {item.assignment_method}</span>
                </li>
              ))
            )}
          </ul>
        </article>
        <article className="rounded-[24px] bg-mist p-6">
          <h2 className="text-[26px] tracking-[-0.23px]">Parent legal entities</h2>
          <ul className="mt-4 space-y-2 text-[15px]">
            {(profile.relationships ?? []).length === 0 ? (
              <li className="text-slate">None recorded</li>
            ) : (
              profile.relationships.map((item) => (
                <li key={`${item.relationship_type}-${item.related_lei}`}>
                  {item.relationship_type.replace("_", " ")} · LEI {item.related_lei}
                  {item.related_company_id ? (
                    <>
                      {" "}
                      ·{" "}
                      <Link to={`/companies/${item.related_company_id}`} className="underline">
                        linked company
                      </Link>
                    </>
                  ) : (
                    <span className="text-ash"> · parent not ingested yet</span>
                  )}
                </li>
              ))
            )}
          </ul>
        </article>
        <article className="rounded-[24px] bg-mist p-6">
          <h2 className="text-[26px] tracking-[-0.23px]">Products and technologies</h2>
          <ul className="mt-4 space-y-2 text-[15px]">
            {profile.products.length === 0 && profile.technologies.length === 0 ? (
              <li className="text-slate">None recorded</li>
            ) : (
              <>
                {profile.products.map((item) => (
                  <li key={`product-${item.product_name}`}>
                    {item.product_name}
                    <span className="text-ash"> · product</span>
                  </li>
                ))}
                {profile.technologies.map((item) => (
                  <li key={`tech-${item.technology_name}`}>
                    {item.technology_name}
                    <span className="text-ash"> · technology</span>
                  </li>
                ))}
              </>
            )}
          </ul>
        </article>
      </section>

      <section className="mt-8 rounded-[20px] bg-paper p-6 shadow-[var(--shadow-float)]">
        <h2 className="text-[26px] tracking-[-0.23px]">Sources</h2>
        <p className="mt-2 text-[15px] text-slate">
          Each row is a stored source record. The hash is of the raw payload.
        </p>
        {sources.isLoading ? <p className="mt-4 text-[15px] text-slate">Loading sources…</p> : null}
        {sources.data && sources.data.length === 0 ? (
          <p className="mt-4 text-[15px] text-slate">No source records linked to this company.</p>
        ) : null}
        <ul className="mt-5 space-y-4">
          {(sources.data ?? []).map((source) => (
            <li key={source.id} className="border-t border-line pt-4">
              <p className="text-[16px]">
                {source.source_name} · {source.external_id}
              </p>
              <p className="mt-1 text-[14px] text-ash">
                Collected {new Date(source.collected_at).toLocaleString()} · {source.payload_hash.slice(0, 12)}
              </p>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
