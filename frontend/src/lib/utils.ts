import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

export const formatPKR = (amount: number) =>
  `PKR ${amount.toLocaleString('en-PK', { maximumFractionDigits: 0 })}`

export const formatUSD = (amount: number) =>
  `$${amount.toLocaleString('en-US', { maximumFractionDigits: 0 })}`

export const formatAED = (amount: number) =>
  `AED ${amount.toLocaleString('en-AE', { maximumFractionDigits: 0 })}`

export const formatMoney = (amount: number, currency?: string) => {
  if (currency === 'PKR') return formatPKR(amount)
  if (currency === 'USD') return formatUSD(amount)
  return formatAED(amount) // AED is the default
}

export const currencySymbol = (currency?: string): string => {
  if (currency === 'PKR') return 'PKR '
  if (currency === 'USD') return '$'
  return 'AED '
}

export const formatPercent = (value: number) =>
  `${value >= 0 ? '+' : ''}${value.toFixed(1)}%`
