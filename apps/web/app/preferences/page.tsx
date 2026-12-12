import { redirect } from "next/navigation";

/** Reading preferences moved into Settings. Old links still work. */
export default function PreferencesPage() {
  redirect("/settings");
}
