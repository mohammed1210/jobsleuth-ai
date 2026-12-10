import Link from 'next/link';
import { notFound } from 'next/navigation';

import HeaderClient from '@/components/HeaderClient';
import { getBackendUrl } from '@/lib/backendConfig';

export const metadata = {
  title: 'Remote jobs • JobSleuth AI',
  robots: { index: false, follow: false },
};

const closingDate = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium', timeStyle: 'short', timeZone: 'Europe/London',
});

type RemoteJob = {
  title: string;
  company: string;
  source: string;
  source_url: string;
  application_url: string;
  countries: string[];
  timezone_offsets: number[];
  salary: { minimum: string | null; maximum: string | null; currency: string; period: string } | null;
  expires_at: string;
};

function formatSalaryBounds({ minimum, maximum }: NonNullable<RemoteJob['salary']>): string {
  if (minimum && maximum) return minimum === maximum ? minimum : `${minimum} – ${maximum}`;
  if (minimum) return `From ${minimum}`;
  return maximum ? `Up to ${maximum}` : '';
}

async function loadRemoteJobs(): Promise<RemoteJob[] | null> {
  try {
    const result = await fetch(`${getBackendUrl()}/jobs/himalayas`, {
      cache: 'no-store',
      signal: AbortSignal.timeout(10_000),
    });
    if (!result.ok) return null;
    const jobs = await result.json();
    return Array.isArray(jobs) ? jobs : null;
  } catch {
    return null;
  }
}

export default async function RemoteJobsPage() {
  if (process.env.NEXT_PUBLIC_HIMALAYAS_LISTINGS_ENABLED !== 'true') notFound();
  const jobs = await loadRemoteJobs();

  return (
    <div className="min-h-screen">
      <HeaderClient />
      <main className="mx-auto max-w-4xl space-y-6 px-6 py-12">
        <Link className="text-brand-700" href="/jobs">← All jobs</Link>
        <h1 className="text-4xl font-bold text-gray-900">Recent remote jobs</h1>
        {jobs === null ? <p>Remote listings are temporarily unavailable.</p> : null}
        {jobs?.length === 0 ? <p>No remote vacancies are currently verified open.</p> : null}
        {jobs?.map((job) => (
          <article className="card space-y-2 p-6" key={job.source_url}>
            <h2 className="text-xl font-semibold">{job.title}</h2>
            <p>{job.company} · {job.countries.join(', ') || 'Worldwide'}</p>
            {job.timezone_offsets.length > 0 && (
              <p>Advertised UTC offsets {job.timezone_offsets.join(', ')}</p>
            )}
            {job.salary && (job.salary.minimum || job.salary.maximum) && (
              <p>{formatSalaryBounds(job.salary)} {job.salary.currency} · {job.salary.period}</p>
            )}
            <p>Closes <time dateTime={job.expires_at}>{closingDate.format(new Date(job.expires_at))}</time> UK time</p>
            <div className="flex flex-wrap items-center gap-4">
              <a className="text-brand-700 underline" href={job.source_url}>{job.source}</a>
              <a className="btn-primary" href={job.application_url}>Apply on the original listing</a>
            </div>
          </article>
        ))}
      </main>
    </div>
  );
}
