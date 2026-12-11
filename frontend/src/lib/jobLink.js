// Where a Maintenance job's "Open" goes: its section of the Maintenance
// page when it has one, else the screen that shows it.
export function jobLink(job) {
  return job.section
    ? { name: 'Maintenance', hash: '#' + job.section }
    : { name: job.screen }
}
