import type { Candidate, Draft, Resume } from './types'

export const reviewKeys = ['headline', 'summary', 'experience', 'projects', 'skills', 'education', 'achievements', 'languages', 'links'] as const
export type ReviewKey = typeof reviewKeys[number]
export type ReviewChoice = 'original' | 'ai' | 'manual'

export function proposedResume(review: Draft): Resume {
  const proposed = structuredClone(review.draft)
  for (const key of ['experience', 'projects'] as const) {
    proposed.content[key] = proposed.content[key].map(entry => {
      const wording = review.suggestion.wordings.find(w => w.id === entry.id)
      return wording ? { ...entry, description: wording.text } : entry
    })
  }
  return proposed
}

export function initialReview(review: Draft, original: Resume): Resume {
  // Start with original content; each proposed section requires a user's choice.
  return { ...structuredClone(review.draft), content: structuredClone(original.content), order: [...original.order], hidden: [...original.hidden] }
}

export function chooseSection(current: Resume, source: Resume, key: ReviewKey): Resume {
  const result = structuredClone(current)
  if (key === 'headline' || key === 'summary') result.content[key] = source.content[key]
  else result.content[key] = structuredClone(source.content[key])
  return result
}

export function sectionChanged(a: Candidate, b: Candidate, key: ReviewKey): boolean {
  return JSON.stringify(a[key]) !== JSON.stringify(b[key])
}
