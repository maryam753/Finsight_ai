import { useEffect, useState } from "react";
import Landing from "./Landing.jsx";
import Dashboard from "./Dashboard.jsx";

const read = () => (location.hash.startsWith("#/app") ? "app" : "home");

export default function App() {
  const [page, setPage] = useState(read());
  useEffect(() => {
    const f = () =>
      setPage((prev) => {
        const next = read();
        if (prev !== next) window.scrollTo(0, 0);
        return next;
      });
    addEventListener("hashchange", f);
    return () => removeEventListener("hashchange", f);
  }, []);
  return page === "app" ? <Dashboard /> : <Landing />;
}
