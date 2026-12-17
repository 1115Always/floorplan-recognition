import axios from 'axios'
import type { ApiErrorBody, RecognizeOptions, RecognizeResponse } from '../types'

const http = axios.create({ baseURL: '/api/v1', timeout: 120_000 })

export class ApiError extends Error {
  code: string
  constructor(code: string, message: string) {
    super(message)
    this.code = code
  }
}

export async function recognize(file: File, options?: RecognizeOptions): Promise<RecognizeResponse> {
  const form = new FormData()
  form.append('file', file)
  if (options) {
    form.append('options', JSON.stringify(options))
  }
  try {
    const { data } = await http.post<RecognizeResponse>('/recognize', form)
    return data
  } catch (err) {
    if (axios.isAxiosError(err) && err.response) {
      const body = err.response.data as Partial<ApiErrorBody> | undefined
      if (body?.error) {
        throw new ApiError(body.error.code, body.error.message)
      }
      throw new ApiError(`HTTP_${err.response.status}`, err.message)
    }
    throw new ApiError('NETWORK_ERROR', err instanceof Error ? err.message : String(err))
  }
}

export async function health(): Promise<{ status: string; version: string }> {
  const { data } = await axios.get('/health')
  return data
}
