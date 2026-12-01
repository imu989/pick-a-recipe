import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

export function parseUtc(raw: string): Date {
  const iso = raw.replace(' ', 'T')
  return new Date(/[zZ]$|[+-]\d{2}:?\d{2}$/.test(iso) ? iso : iso + 'Z')
}

export function formatTokyo(raw: string): string {
  const date = parseUtc(raw)
  return Number.isNaN(date.getTime()) ? raw : date.toLocaleString('ja-JP', { timeZone: 'Asia/Tokyo' })
}
