import Link from "next/link";

export default function NotFound() {
  return (
    <main id="main" className="page-main narrow" tabIndex={-1}>
      <h1>We couldn’t find that page</h1>
      <p>The document may have been deleted, or the link may be incomplete.</p>
      <p>
        <Link href="/workspace">Go to your documents</Link>
      </p>
    </main>
  );
}
