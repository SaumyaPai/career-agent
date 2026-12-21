export type ExperienceItem = {
  title: string;
  company: string;
  location?: string | null;
  start?: string | null;
  end?: string | null;
  bullets: string[];
};
export type ProjectItem = { name: string; tech: string[]; date?: string | null; bullets: string[] };
export type EducationItem = {
  degree: string;
  institution: string;
  field?: string | null;
  start?: string | null;
  end?: string | null;
  score?: string | null;
};

export type Profile = {
  full_name: string | null;
  headline: string | null;
  years_experience: number | string | null;
  skills: string[];
  experience: ExperienceItem[];
  projects: ProjectItem[];
  education: EducationItem[];
  certifications: string[];
  anonymised_summary?: string | null;
  updated_at?: string;
};

export type ResumeInfo = {
  version: number;
  source_filename: string;
  source_type: "pdf" | "docx";
  created_at: string;
};

export type ProfileResponse = { profile: Profile | null; resume: ResumeInfo | null };
export type UploadResponse = {
  profile: Profile;
  resume: ResumeInfo;
  extraction: "ai" | "rules";
};

export type TrackFields = {
  name: string;
  title_synonyms: string[];
  keywords: string[];
  fit_rubric?: string[];
  learning_topics?: string[];
  post_pillars?: string[];
  interview_topics?: string[];
};

export type Preset = TrackFields & {
  slug: string;
  description: string;
  min_years: number;
  max_years: number;
};

export type TrackPrefs = {
  cities: string[];
  remote_ok: boolean;
  industries: string[];
  min_years: number;
  max_years: number;
  priority: number;
  active: boolean;
};

export type Track = TrackFields &
  TrackPrefs & { id: string; preset_slug: string | null; created_at: string; updated_at: string };

export const MAX_ACTIVE_TRACKS = 3;
export const MAX_CITIES = 5;
