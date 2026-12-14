type Props = { title: string; purpose: string };

/** Placeholder for a page that is built in a later phase. Shows no sample data. */
export function PagePlaceholder({ title, purpose }: Props) {
  return (
    <section aria-labelledby="page-title" className="space-y-4">
      <header className="border-b pb-3">
        <h1 id="page-title" className="text-lg font-semibold">
          {title}
        </h1>
        <p className="text-sm text-muted-foreground">{purpose}</p>
      </header>
      <div className="rounded-md border border-dashed p-6 text-sm text-muted-foreground">
        Not built yet. This page will show live data from the API in a later phase.
      </div>
    </section>
  );
}
