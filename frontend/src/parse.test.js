import { describe, expect, it } from 'vitest'

import { toCommand, toDigits, toQuantity, toYesNo } from './parse.js'

describe('toDigits (3-digit check digits)', () => {
  it.each([
    ['four eight two', '482'],
    ['482', '482'],
    ['4 8 2', '482'],
    ['four hundred eighty two', '482'],
    ['four hundred and eighty two', '482'],
    ['four eighty two', '482'],
    ['Four-eight-two.', '482'],
    ['it says four eight two', '482'], // filler words ignored
    ['uh four eight two', '482'],
    ['nine oh three', '903'],
    ['four hundred two', '402'],
    ['six hundred', '600'],
    ['seven fifteen', '715'],
  ])('%j -> %j', (heard, expected) => {
    expect(toDigits(heard)).toBe(expected)
  })

  it.each([
    ['for ate to', '482'],
    ['four ate too', '482'],
    ['won to three', '123'],
    ['oh to five', '025'],
  ])('sound-alikes: %j -> %j', (heard, expected) => {
    expect(toDigits(heard)).toBe(expected)
  })

  it.each([
    ['four eight two four eight two'],
    ['four eight', ''], // too short
    ['4821'],
    ['four eight then two'], // two separate numbers
    ['hundred'],
    ['banana'],
    [''],
  ])('rejects %j', (heard) => {
    expect(toDigits(heard)).toBeNull()
  })
})

describe('toQuantity', () => {
  it.each([
    ['three', 3],
    ['I got 3', 3],
    ['3', 3],
    ['twelve', 12],
    ['twenty four', 24],
    ['one hundred five', 105],
    ['to', 2],
    ['for', 4],
    ['ate', 8],
    ['won', 1],
    ['zero', 0],
    ['none', 0],
    ['nothing', 0],
    ['picked two', 2],
  ])('%j -> %j', (heard, expected) => {
    expect(toQuantity(heard)).toBe(expected)
  })

  it.each([
    ['three four'],
    ['two and then three'],
    ['twenty twenty'],
    ['banana'],
    [''],
  ])('rejects %j', (heard) => {
    expect(toQuantity(heard)).toBeNull()
  })
})

describe('toYesNo (confirming a short)', () => {
  it.each(['yes', 'Yeah', 'yep', 'yes short', 'short', 'correct', 'y'])('%j -> yes', (heard) => {
    expect(toYesNo(heard)).toBe('yes')
  })
  it.each(['no', 'nope', 'Nah', 'no it is not', 'n'])('%j -> no', (heard) => {
    expect(toYesNo(heard)).toBe('no')
  })
  it.each(['maybe', 'yes no', ''])('%j -> null', (heard) => {
    expect(toYesNo(heard)).toBeNull()
  })
})

describe('toCommand (works at any step)', () => {
  it.each([
    ['repeat', 'repeat'],
    ['Repeat that', 'repeat'],
    ['say again', 'repeat'],
    ['say that again', 'repeat'],
    ['stop', 'stop'],
    ['Stop.', 'stop'],
    ['short', 'short'],
    ['it is short', 'short'],
    ['four eight two', null],
    ['shortage', null], // whole words only
  ])('%j -> %j', (heard, expected) => {
    expect(toCommand(heard)).toBe(expected)
  })
})

describe('sound-alikes count only when every word is number-like', () => {
  it.each([
    ['for eight two', '482'], // all number-like: "for" is 4
    ['for hundred eighty two', '482'],
    ['go to four eight two', '482'], // "go" is filler, so "to" is just a word
    ['it says four eight two', '482'],
    ['I need to check', null], // "to" ignored, no number left
    ['hang on', null],
  ])('toDigits(%j) -> %j', (heard, expected) => {
    expect(toDigits(heard)).toBe(expected)
  })

  it.each([
    ['to', 2],
    ['too', 2],
    ['I got 3 for you', 3], // "for" ignored
    ['picked them for you', null], // "for" ignored, no number left
    ['I need to check', null],
    ['hang on', null],
  ])('toQuantity(%j) -> %j', (heard, expected) => {
    expect(toQuantity(heard)).toBe(expected)
  })
})
