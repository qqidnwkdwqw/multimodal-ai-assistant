import { apiRequest } from "./client";
import type { ModuleGraph, SystemConfig, SystemStatus } from "./types";

export function fetchSystemStatus() {
  return apiRequest<SystemStatus>("/system/status");
}

export function fetchSystemConfig() {
  return apiRequest<SystemConfig>("/system/config");
}

export function fetchModuleGraph() {
  return apiRequest<ModuleGraph>("/modules/architecture");
}
