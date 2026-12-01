import type { Instruction, RecipeData } from '../types'

export function instructionLines(instructions: Instruction[] | undefined): string[] {
  return (instructions ?? []).flatMap((instruction) => {
    if (typeof instruction === 'string') return instruction
    if (instruction['@type'] === 'HowToSection') {
      return instruction.itemListElement.map((step) => step.text)
    }
    return instruction.text
  }).filter((line) => line.trim())
}

function ingredientLines(recipe: RecipeData): string[] {
  if (!recipe.recipeIngredients?.length) return recipe.recipeIngredient ?? []
  return recipe.recipeIngredients.map(({ group, food, quantity, unit, notes, raw }) => {
    const line = [food, quantity, unit, notes].filter(Boolean).join(' ') || raw
    return [group, line].filter(Boolean).join(' ')
  })
}

function cleaned(lines: string[]): string[] {
  return lines.map((line) => line.trim().replace(/\s+/g, ' ')).filter(Boolean)
}

function unmatched(lines: string[], other: string[]): string[] {
  const counts = new Map<string, number>()
  for (const line of other) counts.set(line, (counts.get(line) ?? 0) + 1)
  return lines.filter((line) => {
    const count = counts.get(line) ?? 0
    counts.set(line, Math.max(0, count - 1))
    return count === 0
  })
}

export function recipeChanges(before: RecipeData, after: RecipeData) {
  const fields = [
    { label: 'レシピ名', before: [before.name], after: [after.name] },
    { label: '説明', before: [before.description ?? ''], after: [after.description ?? ''] },
    { label: '何人分', before: [before.recipeYield ?? ''], after: [after.recipeYield ?? ''] },
    { label: '材料', before: ingredientLines(before), after: ingredientLines(after) },
    { label: '手順', before: instructionLines(before.recipeInstructions), after: instructionLines(after.recipeInstructions) },
  ]

  return fields.flatMap((field) => {
    const previous = cleaned(field.before)
    const current = cleaned(field.after)
    const added = unmatched(current, previous)
    const removed = unmatched(previous, current)
    const reordered = field.label === '手順' && !added.length && !removed.length &&
      previous.some((line, index) => line !== current[index])

    return added.length || removed.length || reordered
      ? [{ label: field.label, added, removed, reordered }]
      : []
  })
}
