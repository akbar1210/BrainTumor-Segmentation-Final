
import { apiClient } from "./api";

import type {
  Experiment,
  ExperimentCreatePayload,
  ExperimentRun,
} from "../types/experiment";


export async function getExperiments(): Promise<Experiment[]> {
  const response = await apiClient.get<Experiment[]>(
    "/experiments",
  );

  return response.data;
}


export async function createExperiment(
  payload: ExperimentCreatePayload,
): Promise<Experiment> {
  const response = await apiClient.post<Experiment>(
    "/experiments",
    payload,
  );

  return response.data;
}


export async function getExperiment(
  id: string,
): Promise<Experiment> {
  const response = await apiClient.get<Experiment>(
    `/experiments/${id}`,
  );

  return response.data;
}


export async function updateExperiment(
  id: string,
  payload: Partial<ExperimentCreatePayload>,
): Promise<Experiment> {
  const response = await apiClient.patch<Experiment>(
    `/experiments/${id}`,
    payload,
  );

  return response.data;
}


export async function addExperimentRun(
  id: string,
  payload: {
    segmentation_result_id: string;
    evaluation_result_id?: string;
    notes?: string;
  },
): Promise<ExperimentRun> {
  const response = await apiClient.post<ExperimentRun>(
    `/experiments/${id}/runs`,
    payload,
  );

  return response.data;
}


export async function compareExperiments(
  ids: string[],
): Promise<
  Array<{
    experiment: Experiment;
    runs: ExperimentRun[];
  }>
> {
  const response = await apiClient.get<
    Array<{
      experiment: Experiment;
      runs: ExperimentRun[];
    }>
  >(
    "/experiments/compare",
    {
      params: { ids },
      paramsSerializer: {
        indexes: null,
      },
    },
  );

  return response.data;
}
