import type { Folder } from "../types";
import { request } from "./http";

export const listFolders = () => request<Folder[]>("/api/folders");
