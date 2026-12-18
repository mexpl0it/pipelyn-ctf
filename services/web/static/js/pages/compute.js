import { api } from "../api.js";
import { apiError, chip, h, idCell, mono, pageHead, section, table, time } from "../ui.js";

// Agents report in every few seconds while they run.
const ONLINE_MS = 2 * 60 * 1000;

function agentState(agent) {
  const seen = agent.last_seen_at ? Date.parse(agent.last_seen_at) : 0;
  return Date.now() - seen < ONLINE_MS ? chip("online") : chip("offline");
}

function poolCard(pool) {
  return section(pool.name, null,
    h("p", { class: "sub" }, pool.description, pool.description ? " " : null,
      pool.enrollment === "locked" ? "Enrollment is locked: no new agents can join this pool." : null),
    table([
      { label: "Agent", render: (a) => a.name },
      { label: "Id", render: (a) => mono(a.id) },
      { label: "Version", render: (a) => a.version || "Unknown" },
      { label: "State", render: agentState },
      { label: "Last seen", render: (a) => time(a.last_seen_at) },
    ], pool.agents, "No agents yet. An Admin creates an enrollment token, and the agent enrolls with it."));
}

function jobTarget(job) {
  const sink = job.spec && job.spec.sink && job.spec.sink.url;
  return h("span", {}, job.spec && job.spec.pipeline ? job.spec.pipeline : "Ad hoc job", sink ? h("div", { class: "sub" }, mono(sink)) : null);
}

function jobOutcome(job) {
  if (!job.result) return null;
  if (job.result.error) return h("span", { class: "wrap" }, job.result.error);
  return `${job.result.rows ?? 0} rows, sink answered ${job.result.sink ? job.result.sink.status : "nothing"}`;
}

export async function computePage({ ws }) {
  const [pools, jobs] = await Promise.all([api("GET", "/api/v1/compute/pools"), api("GET", "/api/v1/compute/jobs?limit=50")]);
  if (!pools.ok) return apiError(pools);
  if (!jobs.ok) return apiError(jobs);
  const here = pools.data.filter((p) => p.workspace === ws);
  const ourJobs = jobs.data.filter((j) => j.workspace === ws);
  return h("div", {},
    pageHead("Compute", {
      sub: "Pools of agents that run jobs and canvas queries next to your data, in your own network.",
      docs: ["compute", "How pools and agents work"],
    }),
    here.length
      ? here.map(poolCard)
      : h("p", { class: "empty" }, "This workspace has no compute pools. Admins create them through the API."),
    section("Recent jobs", null,
      table([
        { label: "Job", render: (j) => idCell(j.id) },
        { label: "Pool", render: (j) => j.pool },
        { label: "What", render: jobTarget },
        { label: "Status", render: (j) => chip(j.status) },
        { label: "Submitted", render: (j) => h("span", {}, time(j.submitted_at), h("div", { class: "sub" }, j.submitted_by)) },
        { label: "Outcome", render: jobOutcome, class: "wrap" },
      ], ourJobs, "No jobs have run in this workspace yet.")));
}
