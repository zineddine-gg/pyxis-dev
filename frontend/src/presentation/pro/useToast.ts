import { createContext, useContext } from "react";

export type ToastApi = { notify: (text: string) => void; fail: (text: string) => void };

export const ToastContext = createContext<ToastApi | null>(null);

export function useToast(): ToastApi {
  const toast = useContext(ToastContext);
  if (!toast) throw new Error("useToast must be used inside ToastProvider");
  return toast;
}
