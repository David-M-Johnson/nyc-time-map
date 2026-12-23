// NYPL outlines use the same warm ink at both zoom levels, including redraws.
export const surveyClay = ['#fca261', '#fa8855', '#ee7443']
export const clay = ['#fa9356', '#e46648', '#f37b55', '#c74e39', '#ee7450', '#d9533c', '#ffab61']
// Visual emphasis within the publication year only. No observation is
// brought forward, and reversing time produces the same image.
export function surveyOpacity(year: number, time: number) {
  const t = Math.max(0, Math.min(1, (time - year) / 0.85))
  return 0.32 + 0.68 * t * t * (3 - 2 * t)
}
