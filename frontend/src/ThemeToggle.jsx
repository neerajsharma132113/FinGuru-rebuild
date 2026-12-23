import { useState } from "react";
import { getTheme, applyTheme } from "./theme";

function ThemeToggle() {
  const [theme, setTheme] = useState(getTheme());

  function toggle() {
    const next = theme === "dark" ? "light" : "dark";
    applyTheme(next);
    setTheme(next);
  }

  return (
    <button type="button" className="ghost small" onClick={toggle}>
      {theme === "dark" ? "Light mode" : "Dark mode"}
    </button>
  );
}

export default ThemeToggle;