import { newId } from './id'
export const sections = ['summary', 'experience', 'projects', 'skills', 'education', 'achievements', 'languages', 'links'] as const
export type Section = typeof sections[number]
export const labels: Record<Section, string> = { summary: 'О себе', experience: 'Опыт работы', projects: 'Проекты', skills: 'Навыки', education: 'Образование', achievements: 'Достижения и сертификаты', languages: 'Иностранные языки', links: 'Профессиональные ссылки' }
export type Entry = { id: string; title: string; organization: string; start: string; end: string; description: string; url: string }
export type Candidate = { name: string; email: string; phone: string; city: string; headline: string; summary: string } & Record<Exclude<Section, 'summary'>, Entry[]>
export type Resume = { id: string; title: string; content: Candidate; order: Section[]; hidden: Section[]; source_resume_id: string | null; vacancy_id: string | null; updated_at: string }
export type Requirement = { text: string; kind: 'required' | 'optional'; status: 'confirmed' | 'partial' | 'missing' | 'unassessable'; evidence_ids: string[]; explanation: string }
export type Analysis = { position: string; company: string; responsibilities: string[]; requirements: Requirement[]; experience_ids: string[]; project_ids: string[]; recommendations: string[] }
export type Suggestion = { headline: string; summary: string; summary_evidence_ids: string[]; skill_ids: string[]; experience_ids: string[]; project_ids: string[]; wordings: { id: string; text: string }[] }
export type Draft = { draft: Resume; original?: Resume; suggestion: Suggestion; warnings?: string[] }
export type Vacancy = { id: string; text: string; url: string; resume_id: string; original: Resume; analysis: Analysis; score: number | null; created_at: string; adaptation: Draft | null; model: string }
export type Settings = { url: string; model: string; timeout: number }
export type OllamaStatus = { connected: boolean; models: string[]; selected_installed: boolean; capabilities: string[] }
export const emptyCandidate = (): Candidate => ({ name: '', email: '', phone: '', city: '', headline: '', summary: '', experience: [], education: [], skills: [], projects: [], achievements: [], languages: [], links: [] })
export const emptyEntry = (): Entry => ({ id: newId(), title: '', organization: '', start: '', end: '', description: '', url: '' })
export const emptyResume = (content = emptyCandidate()): Resume => ({ id: newId(), title: 'Новое резюме', content: structuredClone(content), order: [...sections], hidden: [], source_resume_id: null, vacancy_id: null, updated_at: '' })
export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let response: Response
  try { response = await fetch('/api' + path, { method, headers: body instanceof FormData ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body) }) }
  catch { throw new Error('Сервер недоступен. Проверьте, запущен ли ResumeFit AI.') }
  if (!response.ok) { const data = await response.json().catch(() => ({})); throw new Error(typeof data.detail === 'string' ? data.detail : `Ошибка сервера (${response.status})`) }
  return response.json() as Promise<T>
}
export function matchScore(a: Analysis): number | null {
  let sum = 0, total = 0
  for (const r of a.requirements) { if (r.status === 'unassessable') continue; const w = r.kind === 'required' ? 2 : 1; total += w; sum += w * ({ confirmed: 1, partial: .5, missing: 0 }[r.status]) }
  return total ? Math.round(sum / total * 1000) / 10 : null
}
