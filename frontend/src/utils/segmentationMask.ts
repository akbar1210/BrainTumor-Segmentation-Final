
import type { SegmentationClassInfo } from "../types/segmentationWorkspace";

export type SemanticMask = number[][];
export type MaskPoint = {
  x: number;
  y: number;
};

export interface MaskStatistics {
  total_pixels: number;
  background_pixels: number;
  glioma_pixels: number;
  meningioma_pixels: number;
  pituitary_pixels: number;
  tumor_pixels: number;
  class_counts: Record<number, number>;
  class_percentages: Record<number, number>;
}

export const SEGMENTATION_CLASSES: SegmentationClassInfo[] = [
  {
    id: 0,
    name: "background",
    label: "Background",
    color: "#000000",
    visible: true,
  },
  {
    id: 1,
    name: "glioma",
    label: "Glioma",
    color: "#ef4444",
    visible: true,
  },
  {
    id: 2,
    name: "meningioma",
    label: "Meningioma",
    color: "#3b82f6",
    visible: true,
  },
  {
    id: 3,
    name: "pituitary",
    label: "Pituitary",
    color: "#22c55e",
    visible: true,
  },
];

export const SEGMENTATION_CLASS_IDS = [0, 1, 2, 3] as const;

export const SEGMENTATION_CLASS_COLORS: Record<number, string> = {
  0: "#000000",
  1: "#ef4444",
  2: "#3b82f6",
  3: "#22c55e",
};

function isValidClassId(classId: number): boolean {
  return Number.isInteger(classId) && classId >= 0 && classId <= 3;
}

function getMaskDimensions(mask: SemanticMask): {
  width: number;
  height: number;
} {
  return {
    height: mask.length,
    width: mask.length > 0 ? mask[0].length : 0,
  };
}

export function cloneMask(mask: SemanticMask): SemanticMask {
  return mask.map((row) => [...row]);
}

export function createEmptyMask(
  width: number,
  height: number,
): SemanticMask {
  const safeWidth = Math.max(0, Math.floor(width));
  const safeHeight = Math.max(0, Math.floor(height));

  return Array.from({ length: safeHeight }, () =>
    Array<number>(safeWidth).fill(0),
  );
}

export function validateMask(mask: SemanticMask): boolean {
  if (!Array.isArray(mask) || mask.length === 0) {
    return false;
  }

  if (!Array.isArray(mask[0]) || mask[0].length === 0) {
    return false;
  }

  const width = mask[0].length;

  return mask.every(
    (row) =>
      Array.isArray(row) &&
      row.length === width &&
      row.every(
        (value) =>
          Number.isInteger(value) && isValidClassId(value),
      ),
  );
}

export function applyBrush(
  mask: SemanticMask,
  x: number,
  y: number,
  radius: number,
  classId: number,
): SemanticMask {
  if (!validateMask(mask) || !isValidClassId(classId)) {
    return mask;
  }

  const result = cloneMask(mask);
  const { width, height } = getMaskDimensions(result);
  const safeRadius = Math.max(0, Math.floor(radius));
  const centerX = Math.round(x);
  const centerY = Math.round(y);
  const radiusSquared = safeRadius * safeRadius;

  const minX = Math.max(0, centerX - safeRadius);
  const maxX = Math.min(width - 1, centerX + safeRadius);
  const minY = Math.max(0, centerY - safeRadius);
  const maxY = Math.min(height - 1, centerY + safeRadius);

  for (let row = minY; row <= maxY; row += 1) {
    for (let column = minX; column <= maxX; column += 1) {
      const dx = column - centerX;
      const dy = row - centerY;

      if (dx * dx + dy * dy <= radiusSquared) {
        result[row][column] = classId;
      }
    }
  }

  return result;
}

export function applyEraser(
  mask: SemanticMask,
  x: number,
  y: number,
  radius: number,
): SemanticMask {
  return applyBrush(mask, x, y, radius, 0);
}

export function countMaskPixels(
  mask: SemanticMask,
  classId?: number,
): number {
  if (!validateMask(mask)) {
    return 0;
  }

  let count = 0;

  for (const row of mask) {
    for (const value of row) {
      if (classId === undefined || value === classId) {
        count += 1;
      }
    }
  }

  return count;
}

export function getMaskArea(
  mask: SemanticMask,
  pixelSpacingX = 1,
  pixelSpacingY = 1,
): number {
  if (!validateMask(mask)) {
    return 0;
  }

  const tumorPixels = mask.reduce(
    (total, row) =>
      total + row.filter((value) => value !== 0).length,
    0,
  );

  return tumorPixels * pixelSpacingX * pixelSpacingY;
}

export function getMaskStatistics(
  mask: SemanticMask,
): MaskStatistics {
  const counts: Record<number, number> = {
    0: 0,
    1: 0,
    2: 0,
    3: 0,
  };

  if (validateMask(mask)) {
    for (const row of mask) {
      for (const value of row) {
        counts[value] += 1;
      }
    }
  }

  const total = counts[0] + counts[1] + counts[2] + counts[3];

  const percentages: Record<number, number> = {
    0: total ? (counts[0] / total) * 100 : 0,
    1: total ? (counts[1] / total) * 100 : 0,
    2: total ? (counts[2] / total) * 100 : 0,
    3: total ? (counts[3] / total) * 100 : 0,
  };

  return {
    total_pixels: total,
    background_pixels: counts[0],
    glioma_pixels: counts[1],
    meningioma_pixels: counts[2],
    pituitary_pixels: counts[3],
    tumor_pixels: counts[1] + counts[2] + counts[3],
    class_counts: counts,
    class_percentages: percentages,
  };
}

export function applyProbabilityThreshold(
  probabilities: number[][][],
  threshold: number,
): SemanticMask {
  if (!Array.isArray(probabilities) || probabilities.length === 0) {
    return [];
  }

  const safeThreshold = Math.min(1, Math.max(0, threshold));

  return probabilities.map((row) =>
    row.map((pixelProbabilities) => {
      if (
        !Array.isArray(pixelProbabilities) ||
        pixelProbabilities.length === 0
      ) {
        return 0;
      }

      let bestClass = 0;
      let bestProbability = Number.NEGATIVE_INFINITY;

      pixelProbabilities.forEach((probability, index) => {
        if (
          index <= 3 &&
          Number.isFinite(probability) &&
          probability > bestProbability
        ) {
          bestProbability = probability;
          bestClass = index;
        }
      });

      if (bestClass === 0 || bestProbability < safeThreshold) {
        return 0;
      }

      return bestClass;
    }),
  );
}

export function resizeMaskNearest(
  mask: SemanticMask,
  targetWidth: number,
  targetHeight: number,
): SemanticMask {
  if (!validateMask(mask)) {
    return createEmptyMask(targetWidth, targetHeight);
  }

  const width = Math.max(1, Math.floor(targetWidth));
  const height = Math.max(1, Math.floor(targetHeight));
  const sourceHeight = mask.length;
  const sourceWidth = mask[0].length;

  const resized = createEmptyMask(width, height);

  for (let y = 0; y < height; y += 1) {
    const sourceY = Math.min(
      sourceHeight - 1,
      Math.floor((y * sourceHeight) / height),
    );

    for (let x = 0; x < width; x += 1) {
      const sourceX = Math.min(
        sourceWidth - 1,
        Math.floor((x * sourceWidth) / width),
      );

      resized[y][x] = mask[sourceY][sourceX];
    }
  }

  return resized;
}
