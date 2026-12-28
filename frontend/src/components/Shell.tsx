import { Link, NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth";

export function Shell() {
  const { user, signOut } = useAuth();

  return (
    <div className="flex min-h-screen flex-col bg-paper">
      <header className="mx-auto flex w-full max-w-[1200px] items-center justify-between px-6 py-6">
        <Link to="/" className="serif text-[22px] tracking-[-0.23px] text-ink">
          CompanyPulse
        </Link>
        <nav className="hidden items-center gap-6 text-[16px] md:flex">
          <NavLink to="/companies" end className="text-ink">
            Companies
          </NavLink>
          {user?.role === "admin" ? (
            <NavLink to="/admin" className="text-ink">
              Ingestion
            </NavLink>
          ) : null}
        </nav>
        <div className="flex items-center gap-3">
          {user ? (
            <>
              <span className="hidden text-[14px] text-slate sm:inline">{user.email}</span>
              <button
                type="button"
                onClick={signOut}
                className="rounded-full border border-ink px-5 py-2 text-[16px]"
              >
                Sign out
              </button>
            </>
          ) : (
            <>
              <Link to="/login" className="text-[16px] text-ink">
                Sign in
              </Link>
              <Link
                to="/register"
                className="rounded-full bg-ink px-5 py-2 text-[16px] text-paper"
              >
                Get started
              </Link>
            </>
          )}
        </div>
      </header>
      <div className="flex gap-4 px-6 pb-2 text-[15px] md:hidden">
        <NavLink to="/companies">Companies</NavLink>
        {user?.role === "admin" ? <NavLink to="/admin">Ingestion</NavLink> : null}
      </div>
      <div className="flex-1">
        <Outlet />
      </div>
      <footer className="mx-auto w-full max-w-[1200px] px-6 py-10 text-[14px] text-slate">
        Profiles only show facts that came from a stored source record.
      </footer>
    </div>
  );
}
