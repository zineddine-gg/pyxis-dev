import { useCallback, useEffect, useRef, useState, type DependencyList } from "react";
import { ApiError, ecranEnArabe } from "../data/http";

export type AsyncState<T> = {
  data: T | undefined;
  error: string | null;
  loading: boolean;
  /** Relance le chargement (après une action, par exemple). */
  reload: () => void;
  /** Remplace la donnée localement sans recharger. */
  setData: (updater: (current: T | undefined) => T | undefined) => void;
};

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return ecranEnArabe() ? "حدث خطأ غير متوقع." : "Une erreur inattendue est survenue.";
}

/** Charge une donnée asynchrone et suit son état ; les réponses périmées sont ignorées. */
export function useAsync<T>(load: () => Promise<T>, deps: DependencyList): AsyncState<T> {
  const [data, setDataState] = useState<T | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  const call = useRef(0);

  useEffect(() => {
    const id = ++call.current;
    setLoading(true);
    setError(null);
    load()
      .then((value) => {
        if (id === call.current) setDataState(value);
      })
      .catch((e: unknown) => {
        if (id === call.current) setError(errorMessage(e));
      })
      .finally(() => {
        if (id === call.current) setLoading(false);
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  const setData = useCallback((updater: (current: T | undefined) => T | undefined) => setDataState(updater), []);

  return { data, error, loading, reload, setData };
}
