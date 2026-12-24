export const inr = (n?: number | null) => n === null || n === undefined ? '–' : '₹' + Math.round(n).toLocaleString('en-IN')
export const lakh = (n: number) => n >= 1e7 ? `₹${(n / 1e7).toFixed(2)} Cr` : n >= 1e5 ? `₹${(n / 1e5).toFixed(2)} L` : inr(n)
export const pct = (n?: number | null, d = 0) => n === null || n === undefined ? '–' : (n * 100).toFixed(d) + '%'
export const day = (s?: string | null) => s ? new Date(s).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : '–'
export const when = (s?: string | null) => s ? new Date(s).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }) : '–'
export const words = (s?: string | null) => { const t = (s ?? '').replace(/_/g, ' '); return t.charAt(0).toUpperCase() + t.slice(1) }
const NAMES: Record<string, string> = {
  duplicate_bill: 'Duplicate bill', impossible_dates: 'Impossible dates', total_mismatch: 'Total mismatch', name_age_mismatch: 'Identity mismatch',
  approve: 'Approve', partial: 'Partial', reject: 'Reject', query: 'Query', SMART: 'Smart Health', FAMILY: 'Family Floater', SENIOR: 'Senior Care',
  id: 'Member ID card', bill: 'Bill', discharge_summary: 'Discharge summary', prescription: 'Prescription', lab_report: 'Lab report', other: 'Other', mixed: 'Several documents', unclassified: 'Unclassified', unreadable: 'Unreadable',
  ocr: 'Reading pages', policy_lookup: 'Core lookup', extraction: 'Extraction', fraud: 'Fraud checks', adjudication: 'Adjudication', download: 'Download', queued: 'Queued', retrying: 'Waiting to retry', failed: 'Failed',
  daycare: 'Day-care', inpatient: 'Inpatient', day_care: 'Day care', network_set: 'Hospital network set', rules_updated: 'Calculated again with the rules for its admission date',
  confirmed_inconsistency: 'Confirmed inconsistency', suspicious_indicator: 'Suspicious indicator', unverified_anomaly: 'Unverified anomaly',
}
export const label = (s?: string | null) => NAMES[s ?? ''] ?? words(s)
