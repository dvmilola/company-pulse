import { Link } from "react-router-dom";
import { useAuth } from "../auth";

export function Home() {
  const { user } = useAuth();

  return (
    <main>
      <section className="relative mx-auto max-w-[1200px] px-6 pb-24 pt-8">
        <p className="text-[14px] text-ash">Company research</p>
        <h1 className="mt-4 max-w-4xl text-[44px] leading-[1.3] tracking-[-0.66px] md:text-[64px] md:tracking-[-0.96px]">
          Find a company, then see <em>where each fact came from</em>.
        </h1>
        <p className="mt-6 max-w-2xl text-[17px] text-slate">
          CompanyPulse keeps the original source record next to the profile. Missing
          fields stay missing. They are not filled in to look complete.
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          <Link
            to={user ? "/companies" : "/register"}
            className="rounded-full bg-ink px-5 py-2.5 text-[16px] text-paper"
          >
            {user ? "Search companies" : "Get started"}
          </Link>
          {user?.role === "admin" ? (
            <Link
              to="/admin"
              className="rounded-full border border-ink px-5 py-2.5 text-[16px] text-ink"
            >
              Run ingestion
            </Link>
          ) : user ? null : (
            <Link
              to="/login"
              className="rounded-full border border-ink px-5 py-2.5 text-[16px] text-ink"
            >
              Sign in
            </Link>
          )}
        </div>

        <div className="mt-16 grid gap-5 md:grid-cols-3">
          <article className="rounded-[20px] bg-paper p-5 shadow-[var(--shadow-float)]">
            <p className="text-[14px] text-ash">Search</p>
            <p className="mt-2 text-[20px] font-medium tracking-[-0.16px]">Paystack</p>
            <p className="mt-1 text-[14px] text-slate">paystack.com · NG</p>
            <div className="mt-4 space-y-2 text-[14px] text-slate">
              <p>Flutterwave · flutterwave.com · NG</p>
              <p>Andela · andela.com · US</p>
            </div>
          </article>
          <article className="rounded-[20px] bg-paper p-5 shadow-[var(--shadow-float)]">
            <p className="text-[14px] text-ash">Profile</p>
            <p className="mt-2 text-[20px] font-medium">Founded 2015</p>
            <p className="mt-1 text-[14px] text-slate">Status active · fintech</p>
            <p className="mt-4 text-[14px] text-slate">
              Headquarters stays blank when the source did not provide it.
            </p>
          </article>
          <article className="rounded-[20px] bg-paper p-5 shadow-[var(--shadow-float)]">
            <p className="text-[14px] text-ash">Source record</p>
            <p className="mt-2 text-[20px] font-medium">csv · csv-paystack</p>
            <p className="mt-1 text-[14px] text-slate">Raw payload kept beside the profile</p>
            <p className="mt-4 text-[14px] text-slate">Hash shown so the row can be checked later.</p>
          </article>
        </div>
      </section>

      <section className="bg-fog">
        <div className="mx-auto grid max-w-[1200px] gap-6 px-6 py-20 md:grid-cols-2">
          <article className="rounded-[24px] bg-mist p-6">
            <p className="text-[14px] text-ash">Sources</p>
            <h2 className="mt-3 text-[26px] tracking-[-0.23px]">Raw records stay put</h2>
            <p className="mt-3 text-[16px] leading-6">
              Wikidata and CSV rows are stored as received. The profile is a second
              layer on top.
            </p>
          </article>
          <article className="rounded-[24px] bg-mist p-6">
            <p className="text-[14px] text-ash">Matching</p>
            <h2 className="mt-3 text-[26px] tracking-[-0.23px]">Names do not merge firms</h2>
            <p className="mt-3 text-[16px] leading-6">
              Two companies can share a similar name. Linking needs an identifier,
              not a fuzzy match.
            </p>
          </article>
        </div>
      </section>

      <section className="mx-auto max-w-[1200px] px-6 py-20">
        <article className="rounded-[24px] bg-peach p-10 text-sienna">
          <p className="text-[14px]">Coverage</p>
          <h2 className="mt-3 text-[26px] tracking-[-0.23px]">Absence is not proof</h2>
          <p className="mt-3 max-w-2xl text-[18px] leading-7">
            If a field is blank, we do not have it from the sources wired up so
            far. That is not the same as the company lacking it.
          </p>
        </article>
      </section>
    </main>
  );
}
