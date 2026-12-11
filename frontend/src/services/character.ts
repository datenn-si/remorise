import type { CharacterProfile, CharacterState, CharacterTerms } from '../types/character';
import { DEFAULT_SPRITE, type SpriteConfig } from '../lib/spriteLayers';
import { apiUrl, request } from './api';

export function getCharacter(signal?: AbortSignal): Promise<CharacterProfile> {
  return request<CharacterProfile>('/api/character', { signal });
}

export function getCharacterTerms(signal?: AbortSignal): Promise<CharacterTerms> {
  return request<CharacterTerms>('/api/character/terms', { signal });
}

export function getCharacterState(signal?: AbortSignal): Promise<CharacterState> {
  return request<CharacterState>('/api/character/state', { signal });
}

export function getCharacterLayers(signal?: AbortSignal): Promise<SpriteConfig> {
  return request<Partial<SpriteConfig>>('/api/character/layers', { signal }).then((sprite) => ({
    // A character without layers.json (a VRM-only character, say)
    // gets back only root/available/vrm_available/vrm. Fill the rest
    // from the defaults so callers can read emotions, blink, and
    // friends without checking for a missing sprite definition.
    // The eye/tear frame lists stay out of the fill: an empty split
    // list would read as a split definition and shadow a shared
    // list the payload does carry.
    image: DEFAULT_SPRITE.image,
    paint: DEFAULT_SPRITE.paint,
    poses: DEFAULT_SPRITE.poses,
    expressions: DEFAULT_SPRITE.expressions,
    extras: DEFAULT_SPRITE.extras,
    marks: DEFAULT_SPRITE.marks,
    blink: DEFAULT_SPRITE.blink,
    talk: DEFAULT_SPRITE.talk,
    emotions: DEFAULT_SPRITE.emotions,
    ...sprite,
    root: apiUrl(sprite.root ?? DEFAULT_SPRITE.root),
  }));
}
