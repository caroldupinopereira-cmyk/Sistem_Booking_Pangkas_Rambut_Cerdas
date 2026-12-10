import { createRoot } from "react-dom/client";
import LoaderGrid from "@/components/ui/loader-grid";

/** Mount a small React island; callers must dispose it before replacing its host. */
export function mountLoader(element: HTMLElement): () => void {
  const root = createRoot(element);
  root.render(<LoaderGrid />);
  return () => root.unmount();
}
