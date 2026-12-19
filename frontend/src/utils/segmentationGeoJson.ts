
export type TumorClassId = 1 | 2 | 3;

export type Point2D = [number, number];

export interface PolygonFeatureProperties {
  class_id: TumorClassId;
  class_name: string;
  image_width: number;
  image_height: number;
  coordinate_system: "pixel";
  source: "semantic_mask";
}

export interface PolygonFeature {
  type: "Feature";
  properties: PolygonFeatureProperties;
  geometry: {
    type: "Polygon";
    coordinates: Point2D[][];
  };
}

export interface SegmentationFeatureCollection {
  type: "FeatureCollection";
  name: string;
  features: PolygonFeature[];
  metadata: {
    format: "BrainTumor-Segmentation GeoJSON";
    version: "1.0.0";
    image_width: number;
    image_height: number;
    coordinate_system: "pixel";
    label_schema: "with_background" | "binary_foreground";
    classes: Record<string, string>;
  };
}

export interface SemanticMaskInput {
  data: Uint8Array;
  width: number;
  height: number;
}

interface DirectedEdge {
  start: Point2D;
  end: Point2D;
  used: boolean;
}

interface Ring {
  points: Point2D[];
  area: number;
}

const CLASS_NAMES: Record<TumorClassId, string> = {
  1: "Glioma",
  2: "Meningioma",
  3: "Pituitary",
};

const CLASS_IDS: TumorClassId[] = [1, 2, 3];

function pointKey(point: Point2D): string {
  return `${point[0]},${point[1]}`;
}

function signedArea(points: Point2D[]): number {
  let area = 0;

  for (let i = 0; i < points.length - 1; i += 1) {
    const current = points[i];
    const next = points[i + 1];

    area += current[0] * next[1] - next[0] * current[1];
  }

  return area / 2;
}

function samePoint(a: Point2D, b: Point2D): boolean {
  return a[0] === b[0] && a[1] === b[1];
}

function closeRing(points: Point2D[]): Point2D[] {
  if (points.length < 3) {
    return [];
  }

  const result = [...points];

  if (!samePoint(result[0], result[result.length - 1])) {
    result.push([...result[0]]);
  }

  return result;
}

function simplifyRing(points: Point2D[]): Point2D[] {
  if (points.length <= 4) {
    return points;
  }

  const open = points.slice(0, -1);
  const simplified: Point2D[] = [];

  for (let i = 0; i < open.length; i += 1) {
    const previous = open[(i - 1 + open.length) % open.length];
    const current = open[i];
    const next = open[(i + 1) % open.length];

    const collinear =
      (current[0] - previous[0]) * (next[1] - current[1]) ===
      (current[1] - previous[1]) * (next[0] - current[0]);

    if (!collinear) {
      simplified.push(current);
    }
  }

  return closeRing(simplified);
}

function isInsideRing(point: Point2D, ring: Point2D[]): boolean {
  let inside = false;

  for (
    let i = 0, j = ring.length - 1;
    i < ring.length;
    j = i, i += 1
  ) {
    const xi = ring[i][0];
    const yi = ring[i][1];
    const xj = ring[j][0];
    const yj = ring[j][1];

    const intersects =
      (yi > point[1]) !== (yj > point[1]) &&
      point[0] <
        ((xj - xi) * (point[1] - yi)) / (yj - yi) + xi;

    if (intersects) {
      inside = !inside;
    }
  }

  return inside;
}

function getDirection(edge: DirectedEdge): Point2D {
  return [
    edge.end[0] - edge.start[0],
    edge.end[1] - edge.start[1],
  ];
}

function turnPriority(
  incoming: Point2D,
  outgoing: Point2D,
): number {
  const cross =
    incoming[0] * outgoing[1] -
    incoming[1] * outgoing[0];

  const dot =
    incoming[0] * outgoing[0] +
    incoming[1] * outgoing[1];

  // Prefer right turns, then straight, then left turns.
  if (cross > 0) return 0;
  if (dot > 0) return 1;
  if (cross < 0) return 2;

  return 3;
}

function buildBoundaryEdges(
  mask: Uint8Array,
  width: number,
  height: number,
  classId: TumorClassId,
): DirectedEdge[] {
  const edges: DirectedEdge[] = [];

  const isClass = (x: number, y: number): boolean => {
    if (x < 0 || y < 0 || x >= width || y >= height) {
      return false;
    }

    return mask[y * width + x] === classId;
  };

  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      if (!isClass(x, y)) {
        continue;
      }

      // Each pixel is treated as a square cell.
      // Only exposed edges are included.

      if (!isClass(x, y - 1)) {
        edges.push({
          start: [x, y],
          end: [x + 1, y],
          used: false,
        });
      }

      if (!isClass(x + 1, y)) {
        edges.push({
          start: [x + 1, y],
          end: [x + 1, y + 1],
          used: false,
        });
      }

      if (!isClass(x, y + 1)) {
        edges.push({
          start: [x + 1, y + 1],
          end: [x, y + 1],
          used: false,
        });
      }

      if (!isClass(x - 1, y)) {
        edges.push({
          start: [x, y + 1],
          end: [x, y],
          used: false,
        });
      }
    }
  }

  return edges;
}

function traceRings(edges: DirectedEdge[]): Ring[] {
  const outgoing = new Map<string, DirectedEdge[]>();

  for (const edge of edges) {
    const key = pointKey(edge.start);
    const list = outgoing.get(key) ?? [];

    list.push(edge);
    outgoing.set(key, list);
  }

  const rings: Ring[] = [];

  for (const firstEdge of edges) {
    if (firstEdge.used) {
      continue;
    }

    const points: Point2D[] = [firstEdge.start];
    let currentEdge = firstEdge;
    let closed = false;

    const maximumSteps = edges.length + 1;

    for (let step = 0; step < maximumSteps; step += 1) {
      if (currentEdge.used) {
        break;
      }

      currentEdge.used = true;
      points.push(currentEdge.end);

      if (samePoint(currentEdge.end, firstEdge.start)) {
        closed = true;
        break;
      }

      const candidates = (outgoing.get(pointKey(currentEdge.end)) ?? [])
        .filter((edge) => !edge.used);

      if (candidates.length === 0) {
        break;
      }

      const incoming = getDirection(currentEdge);

      candidates.sort((a, b) => {
        const priorityA = turnPriority(incoming, getDirection(a));
        const priorityB = turnPriority(incoming, getDirection(b));

        return priorityA - priorityB;
      });

      currentEdge = candidates[0];
    }

    if (!closed) {
      continue;
    }

    const simplified = simplifyRing(closeRing(points));

    if (simplified.length < 4) {
      continue;
    }

    const area = signedArea(simplified);

    if (Math.abs(area) < 0.5) {
      continue;
    }

    rings.push({
      points: simplified,
      area,
    });
  }

  return rings;
}

function groupRingsIntoPolygons(rings: Ring[]): Point2D[][][] {
  const outerRings = rings
    .filter((ring) => ring.area > 0)
    .sort((a, b) => Math.abs(b.area) - Math.abs(a.area));

  const holeRings = rings.filter((ring) => ring.area < 0);

  const polygons: Point2D[][][] = outerRings.map((ring) => [
    ring.points,
  ]);

  for (const hole of holeRings) {
    const probe = hole.points[0];

    let targetIndex = -1;
    let smallestArea = Number.POSITIVE_INFINITY;

    for (let i = 0; i < outerRings.length; i += 1) {
      const outer = outerRings[i];

      if (
        Math.abs(outer.area) < smallestArea &&
        isInsideRing(probe, outer.points)
      ) {
        targetIndex = i;
        smallestArea = Math.abs(outer.area);
      }
    }

    if (targetIndex >= 0) {
      polygons[targetIndex].push(hole.points);
    }
  }

  return polygons;
}

function validateMask(
  input: SemanticMaskInput,
  labelSchema: "with_background" | "binary_foreground",
): void {
  if (!Number.isInteger(input.width) || input.width <= 0) {
    throw new Error("Mask width must be a positive integer.");
  }

  if (!Number.isInteger(input.height) || input.height <= 0) {
    throw new Error("Mask height must be a positive integer.");
  }

  if (!(input.data instanceof Uint8Array)) {
    throw new Error("Mask data must be a Uint8Array.");
  }

  if (input.data.length !== input.width * input.height) {
    throw new Error(
      "Mask data length does not match width × height.",
    );
  }

  for (let i = 0; i < input.data.length; i += 1) {
    const value = input.data[i];

    const maximumClassId = labelSchema === "binary_foreground" ? 1 : 3;

    if (value < 0 || value > maximumClassId) {
      throw new Error(
        labelSchema === "binary_foreground"
          ? `Invalid binary class ID ${value} at pixel ${i}. Expected 0–1.`
          : `Invalid semantic class ID ${value} at pixel ${i}. Expected 0–3.`,
      );
    }
  }
}

/**
 * Convert a 4-class semantic mask into GeoJSON.
 *
 * Coordinates are pixel coordinates:
 * - origin: top-left
 * - x: increases to the right
 * - y: increases downward
 *
 * Background class 0 is excluded.
 */
export function semanticMaskToGeoJSON(
  input: SemanticMaskInput,
  options?: {
    name?: string;
    includeEmptyClasses?: boolean;
    labelSchema?: "with_background" | "binary_foreground";
  },
): SegmentationFeatureCollection {
  const labelSchema = options?.labelSchema ?? "with_background";
  validateMask(input, labelSchema);

  const features: PolygonFeature[] = [];

  const classIds: TumorClassId[] = labelSchema === "binary_foreground" ? [1] : CLASS_IDS;
  const classNames: Record<number, string> = labelSchema === "binary_foreground"
    ? { 1: "Tumor foreground (binary)" }
    : CLASS_NAMES;

  for (const classId of classIds) {
    const edges = buildBoundaryEdges(
      input.data,
      input.width,
      input.height,
      classId,
    );

    if (edges.length === 0) {
      if (options?.includeEmptyClasses) {
        continue;
      }

      continue;
    }

    const rings = traceRings(edges);
    const polygons = groupRingsIntoPolygons(rings);

    for (const polygonCoordinates of polygons) {
      if (polygonCoordinates.length === 0) {
        continue;
      }

      features.push({
        type: "Feature",
        properties: {
          class_id: classId,
          class_name: classNames[classId],
          image_width: input.width,
          image_height: input.height,
          coordinate_system: "pixel",
          source: "semantic_mask",
        },
        geometry: {
          type: "Polygon",
          coordinates: polygonCoordinates,
        },
      });
    }
  }

  return {
    type: "FeatureCollection",
    name: options?.name ?? "BrainTumor-Segmentation",
    features,
    metadata: {
      format: "BrainTumor-Segmentation GeoJSON",
      version: "1.0.0",
      image_width: input.width,
      image_height: input.height,
      coordinate_system: "pixel",
      label_schema: labelSchema,
      classes: labelSchema === "binary_foreground"
        ? { 0: "Background", 1: "Tumor foreground (binary)" }
        : {
            0: "Background",
            1: "Glioma",
            2: "Meningioma",
            3: "Pituitary",
          },
    },
  };
}

/**
 * Download a GeoJSON FeatureCollection.
 */
export function downloadGeoJSON(
  geojson: SegmentationFeatureCollection,
  filename = "segmentation.geojson",
): void {
  const blob = new Blob(
    [JSON.stringify(geojson, null, 2)],
    {
      type: "application/geo+json;charset=utf-8",
    },
  );

  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");

  anchor.href = url;
  anchor.download = filename;
  anchor.style.display = "none";

  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();

  URL.revokeObjectURL(url);
}

/**
 * Parse and validate a GeoJSON file.
 */
export async function readGeoJSONFile(
  file: File,
): Promise<SegmentationFeatureCollection> {
  if (!file.name.toLowerCase().endsWith(".geojson")) {
    throw new Error("Please select a .geojson file.");
  }

  const raw = await file.text();

  let parsed: unknown;

  try {
    parsed = JSON.parse(raw);
  } catch {
    throw new Error("The selected file is not valid JSON.");
  }

  if (
    !parsed ||
    typeof parsed !== "object" ||
    !("type" in parsed) ||
    parsed.type !== "FeatureCollection" ||
    !("features" in parsed) ||
    !Array.isArray(parsed.features) ||
    !("metadata" in parsed)
  ) {
    throw new Error("Invalid segmentation GeoJSON FeatureCollection.");
  }

  const collection = parsed as SegmentationFeatureCollection;

  if (
    collection.metadata?.format !==
      "BrainTumor-Segmentation GeoJSON" ||
    collection.metadata?.coordinate_system !== "pixel" ||
    !["with_background", "binary_foreground"].includes(
      collection.metadata?.label_schema,
    )
  ) {
    throw new Error(
      "Unsupported GeoJSON schema or coordinate system.",
    );
  }

  const allowedClassIds: number[] = collection.metadata.label_schema === "binary_foreground"
    ? [1]
    : [1, 2, 3];

  for (const feature of collection.features) {
    if (
      feature.type !== "Feature" ||
      feature.geometry?.type !== "Polygon" ||
      !allowedClassIds.includes(feature.properties?.class_id)
    ) {
      throw new Error("GeoJSON contains an unsupported feature.");
    }

    if (
      feature.properties.image_width !==
        collection.metadata.image_width ||
      feature.properties.image_height !==
        collection.metadata.image_height
    ) {
      throw new Error(
        "Feature dimensions do not match collection metadata.",
      );
    }

    if (
      !Array.isArray(feature.geometry.coordinates) ||
      feature.geometry.coordinates.length === 0
    ) {
      throw new Error("GeoJSON polygon has no coordinate rings.");
    }

    for (const ring of feature.geometry.coordinates) {
      if (
        !Array.isArray(ring) ||
        ring.length < 4 ||
        !samePoint(ring[0], ring[ring.length - 1])
      ) {
        throw new Error(
          "GeoJSON contains an invalid or unclosed polygon ring.",
        );
      }

      for (const point of ring) {
        if (
          !Array.isArray(point) ||
          point.length !== 2 ||
          !Number.isFinite(point[0]) ||
          !Number.isFinite(point[1]) ||
          point[0] < 0 ||
          point[1] < 0 ||
          point[0] > collection.metadata.image_width ||
          point[1] > collection.metadata.image_height
        ) {
          throw new Error(
            "GeoJSON contains coordinates outside image bounds.",
          );
        }
      }
    }
  }

  return collection;
}
