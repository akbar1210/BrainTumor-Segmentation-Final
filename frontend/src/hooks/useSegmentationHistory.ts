
import {
  useCallback,
  useState,
} from "react";

import {
  cloneMask,
} from "../utils/segmentationMask";

interface HistoryState {
  past: number[][][];
  present: number[][];
  future: number[][][];
}

const MAX_HISTORY = 50;

export function useSegmentationHistory(
  initialMask: number[][],
) {
  const [history, setHistory] = useState<HistoryState>(() => ({
    past: [],
    present: cloneMask(initialMask),
    future: [],
  }));

  // Menyimpan perubahan mask baru.
  const commit = useCallback((nextMask: number[][]) => {
    setHistory((current) => ({
      past: [
        ...current.past,
        cloneMask(current.present),
      ].slice(-MAX_HISTORY),

      present: cloneMask(nextMask),

      future: [],
    }));
  }, []);

  // Mengembalikan mask sebelumnya.
  const undo = useCallback(() => {
    setHistory((current) => {
      if (current.past.length === 0) {
        return current;
      }

      const previous =
        current.past[current.past.length - 1];

      return {
        past: current.past.slice(0, -1),

        present: cloneMask(previous),

        future: [
          cloneMask(current.present),
          ...current.future,
        ],
      };
    });
  }, []);

  // Mengembalikan mask setelah undo.
  const redo = useCallback(() => {
    setHistory((current) => {
      if (current.future.length === 0) {
        return current;
      }

      const next = current.future[0];

      return {
        past: [
          ...current.past,
          cloneMask(current.present),
        ].slice(-MAX_HISTORY),

        present: cloneMask(next),

        future: current.future.slice(1),
      };
    });
  }, []);

  // Menghapus seluruh riwayat dan mengembalikan mask awal.
  const reset = useCallback((mask: number[][]) => {
    setHistory({
      past: [],
      present: cloneMask(mask),
      future: [],
    });
  }, []);

  return {
    mask: history.present,
    canUndo: history.past.length > 0,
    canRedo: history.future.length > 0,
    commit,
    undo,
    redo,
    reset,
  };
}
