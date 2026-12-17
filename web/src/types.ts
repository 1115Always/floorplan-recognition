// 与 docs/api-contract.md 对应的类型定义

export interface ScaleLine {
  p1: [number, number]
  p2: [number, number]
  actualLengthM: number
}

export interface RecognizeOptions {
  scale?: number | null
  scaleLine?: ScaleLine | null
}

export interface ImageSize {
  width: number
  height: number
}

export interface Wall {
  id: string
  p1: [number, number]
  p2: [number, number]
  thicknessPx: number
  thicknessMm: number | null
}

export interface Contour {
  polygon: [number, number][]
}

export interface RecognizeResponse {
  requestId: string
  imageSize: ImageSize
  workingSize: ImageSize
  scale: number | null
  scaleSource: 'provided' | 'scaleLine' | null
  walls: Wall[]
  contour: Contour | null
  elapsedMs: number
  warnings: string[]
}

export interface ApiErrorBody {
  error: {
    code: string
    message: string
  }
}

export type ScaleMode = 'none' | 'input' | 'line'

export type ActiveTool = 'select' | 'line'

export interface Layers {
  base: boolean
  walls: boolean
  contour: boolean
  scaleLine: boolean
}

export interface FileInfo {
  name: string
  size: number
  width: number
  height: number
}

export interface PixelPoint {
  x: number
  y: number
}

/** 画布上用户画的标注线（原图像素坐标） */
export interface ScaleLinePoints {
  p1: [number, number]
  p2: [number, number]
}

export interface AppError {
  code: string
  message: string
}
