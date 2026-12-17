import { readStored, writeStored } from "@/shared/lib/storage";

export type Mode = "video" | "album";

export const lastMode = (): Mode => (readStored("mode") === "album" ? "album" : "video");
export const rememberMode = (mode: Mode) => writeStored("mode", mode);

export const lastFolder = () => readStored("folder");
export const rememberFolder = (name: string) => writeStored("folder", name);
