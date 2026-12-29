// Alias de los tipos generados desde el OpenAPI del backend (npm run gen:api).
import type { components } from './schema'

type Schemas = components['schemas']

export type SubstationCollection = Schemas['SubstationCollection']
export type SubstationFeature = Schemas['SubstationFeature']
export type SubstationProperties = Schemas['SubstationProperties']
export type CapacityLevel = Schemas['CapacityLevel']
export type BulletinPage = Schemas['BulletinPage']
export type Bulletin = Schemas['BulletinOut']
export type Classification = Schemas['ClassificationOut']
export type Project = Schemas['ProjectOut']
export type ProjectPage = Schemas['ProjectPage']
export type Stats = Schemas['Stats']
export type ScraperStatus = Schemas['ScraperStatus']
