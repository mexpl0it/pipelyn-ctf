// Mirror of the server's role capabilities, used only to decide which controls to show.
const VIEWER = ["pipelines.read", "runs.read", "connections.read"];
const BUILDER = [...VIEWER, "pipelines.write", "runs.write", "schedules.write", "webhooks.write", "canvas.use", "audit.read", "keys.own"];
const ADMIN = [...BUILDER, "connections.write", "jobs.write", "pools.manage"];
const OWNER = [...ADMIN, "members.manage"];

export const ROLE_CAPS = {
  Viewer: new Set(VIEWER),
  Builder: new Set(BUILDER),
  Admin: new Set(ADMIN),
  Owner: new Set(OWNER),
};
