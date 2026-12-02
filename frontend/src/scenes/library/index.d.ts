import type { ComponentType } from "react";
import type { RevealDirection } from "../../api/types";

export interface SceneProps {
  direction: RevealDirection;
  resolveOutcome?: "pending" | "found" | "none";
  onResolved?: (variant: "found" | "none") => void;
  onTimeout?: () => void;
  onRetry?: () => void;
  onError?: (error: { code: string; field: string; message: string }) => void;
  minPlayMs?: number;
  patientMs?: number;
  timeoutMs?: number;
  className?: string;
}

export const SceneALantern: ComponentType<SceneProps>;
export const SceneBFog: ComponentType<SceneProps>;
export const SceneCFirefly: ComponentType<SceneProps>;
export const SceneDPumpkin: ComponentType<SceneProps>;
