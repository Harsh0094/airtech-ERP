// DD-016 rule 2: enquiry phone and email checks in the form. Run with `npm test`.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  NEED_ONE_PHONE,
  contactErrors,
  displayMobile,
  emailError,
  landlineError,
  mobileDigits,
  mobileError,
} from '../src/lib/contact.ts'

const base = { phone_country_code: '+91', phone: '', landline_number: '', email: 'a@b.co' }

test('an Indian mobile needs exactly 10 digits, spaces and dashes allowed', () => {
  assert.equal(mobileError('98200 00000', '+91'), undefined)
  assert.equal(mobileError('98200-0000', '+91'), 'Indian mobile number must have exactly 10 digits')
  assert.equal(mobileError('98200abcde', '+91'), 'Mobile number may contain digits only')
  assert.equal(mobileDigits('(98200) 00-000'), '9820000000')
})

test('other country codes take 4 to 14 digits', () => {
  assert.equal(mobileError('50 123 4567', '+971'), undefined)
  assert.equal(mobileError('123', '+971'), 'Mobile number must have 4 to 14 digits')
})

test('landline needs 6 to 15 digits', () => {
  assert.equal(landlineError('022 2345 6789'), undefined)
  assert.match(landlineError('12-34') ?? '', /6 to 15/)
  assert.match(landlineError('022 ext 5') ?? '', /6 to 15/)
})

test('mobile or landline is required, and email is required and valid', () => {
  assert.equal(contactErrors(base).phone, NEED_ONE_PHONE)
  assert.equal(contactErrors({ ...base, landline_number: '022 2345 6789' }).phone, undefined)
  assert.equal(contactErrors({ ...base, phone: '9820000000', phone_country_code: '91' }).phone_country_code,
    'Country code must look like +91')
  assert.equal(emailError(''), 'Email is required')
  assert.equal(emailError('not-an-email'), 'Enter a valid email address')
})

test('mobile display adds the code, older rows show their stored text', () => {
  assert.equal(displayMobile('9820000000', '+91'), '+91 9820000000')
  assert.equal(displayMobile('+91 98200 00000', null), '+91 98200 00000')
  assert.equal(displayMobile(null, '+91'), '')
})

test('DD-017 (BUG-03): "digits only" only for non-empty input with other characters', () => {
  for (const blank of ['', '   ', '-', '( )', ' - - ']) assert.equal(mobileError(blank, '+91'), undefined)
  assert.equal(mobileError('abc', '+91'), 'Mobile number may contain digits only')
  assert.equal(mobileError('+919820000000', '+91'), 'Mobile number may contain digits only')
  // Only separators counts as no mobile at all, so the mobile-or-landline rule applies.
  const base = { phone_country_code: '+91', phone: ' - ', landline_number: '', email: 'a@b.co' }
  assert.equal(contactErrors(base).phone, NEED_ONE_PHONE)
})
