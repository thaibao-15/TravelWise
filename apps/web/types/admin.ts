export type AdminTheme = "light" | "dark";

export interface AdminUser {
  id: number;
  email: string;
  full_name?: string | null;
  avatar_url?: string | null;
  role: string;
  is_active: boolean;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface AdminUserUpdate {
  full_name?: string | null;
  avatar_url?: string | null;
  is_active?: boolean;
}

export interface AdminCategory {
  id: number;
  name: string;
  description?: string | null;
}

export interface AdminCategoryCreate {
  name: string;
  description?: string | null;
}

export interface AdminPlaceImage {
  id: number;
  url?: string | null;
  description?: string | null;
  is_primary: boolean;
}

export interface AdminRestaurantDetail {
  cuisine_type?: string | null;
  price_range?: string | null;
  is_vegetarian?: boolean | null;
}

export interface AdminHotelDetail {
  star_rating?: number | null;
  price_per_night?: number | string | null;
  amenities?: string | null;
  phone?: string | null;
  website?: string | null;
  email?: string | null;
  rooms?: number | null;
  beds?: number | null;
}

export interface AdminPlace {
  id: number;
  name: string;
  description?: string | null;
  address?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  category_id?: number | null;
  rating_avg?: number | null;
  review_count?: number | null;
  is_deleted: boolean;
  created_at: string;
  updated_at: string;
  images: AdminPlaceImage[];
  restaurant_detail?: AdminRestaurantDetail | null;
  hotel_detail?: AdminHotelDetail | null;
}

export interface AdminPlaceCreate {
  name: string;
  description?: string | null;
  address?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  category_id?: number | null;
}

export interface AdminPlaceImageCreate {
  url: string;
  description?: string | null;
  is_primary?: boolean;
}

export interface AdminKnowledgeArticle {
  id: number;
  place_id?: number | null;
  title?: string | null;
  content?: string | null;
  source?: string | null;
  created_at: string;
}

export interface AdminKnowledgeCreate {
  place_id: number;
  title?: string | null;
  content: string;
  source?: string | null;
}

export interface AdminTripSummary {
  id: number;
  name?: string | null;
  destination_city?: string | null;
  destination_country?: string | null;
  status: string;
  start_date?: string | null;
  end_date?: string | null;
  days_count: number;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface AdminTripListResponse {
  total: number;
  skip: number;
  limit: number;
  items: AdminTripSummary[];
}

export interface AdminTripUpdate {
  name?: string | null;
  status?: string | null;
  destination_city?: string | null;
  destination_country?: string | null;
  start_date?: string | null;
  end_date?: string | null;
}

export interface AdminItineraryPlaceSummary {
  place_id: number;
  name: string;
  category?: string | null;
  address?: string | null;
  description?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  image_url?: string | null;
}

export interface AdminItineraryActivity {
  id: number;
  itinerary_day_id: number;
  order_index: number;
  activity_type: string;
  place_id?: number | null;
  place?: AdminItineraryPlaceSummary | null;
  title: string;
  description?: string | null;
  start_time?: string | null;
  end_time?: string | null;
  duration_minutes?: number | null;
  estimated_cost?: number | null;
  travel_duration_minutes?: number | null;
  travel_distance_km?: number | null;
  note?: string | null;
}

export interface AdminItineraryDay {
  id: number;
  trip_id: number;
  day_number: number;
  date?: string | null;
  title?: string | null;
  description?: string | null;
  activities: AdminItineraryActivity[];
}

export interface AdminItineraryDetail {
  trip_id: number;
  name?: string | null;
  destination?: string | null;
  destination_city?: string | null;
  destination_country?: string | null;
  status: string;
  start_date?: string | null;
  end_date?: string | null;
  duration_days: number;
  total_activities: number;
  estimated_total_cost?: number | null;
  currency: string;
  days: AdminItineraryDay[];
  created_at?: string | null;
  updated_at?: string | null;
}

export interface AdminReviewImage {
  id: number;
  image_url: string;
  caption?: string | null;
  created_at?: string | null;
}

export interface AdminReviewAuthor {
  id: number;
  email: string;
  full_name?: string | null;
  avatar_url?: string | null;
}

export interface AdminReview {
  id: number;
  user_id: number;
  place_id: number;
  user?: AdminReviewAuthor | null;
  rating: number;
  title?: string | null;
  comment?: string | null;
  visited_at?: string | null;
  trip_type?: string | null;
  helpful_count: number;
  is_helpful_voted?: boolean | null;
  owner_reply?: string | null;
  owner_replied_at?: string | null;
  is_visible?: boolean;
  images: AdminReviewImage[];
  created_at: string;
  updated_at?: string | null;
}

export interface AdminReviewListResponse {
  items: AdminReview[];
  total: number;
  rating_avg: number;
  rating_breakdown: Record<string, number>;
}

export interface AdminConversation {
  id: number;
  user_id?: number | null;
  title?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdminMessage {
  id: number;
  conversation_id: number;
  sender: string;
  content: string;
  audio_url?: string | null;
  created_at: string;
}

export interface LLMTestResponse {
  status: string;
  provider: string;
  model: string;
  response: string;
}

export interface RAGSearchResultItem {
  content: string;
  score: number;
  metadata: {
    knowledge_id?: number | null;
    place_id?: number | null;
    place_name?: string | null;
    place_address?: string | null;
    latitude?: number | null;
    longitude?: number | null;
    title?: string | null;
    source?: string | null;
    chunk_index?: number | null;
  };
}

export interface RAGSearchResponse {
  query: string;
  results: RAGSearchResultItem[];
}

export interface LiveKitStatus {
  is_configured: boolean;
  server_url?: string | null;
  agent_name: string;
}

export interface TTSStatus {
  is_configured: boolean;
  speaker_id: string;
  model: string;
  audio_format: string;
  ws_url: string;
}

export interface STTStatus {
  is_configured: boolean;
  model: string;
  language: string;
  ws_url: string;
}

export interface BlazeVoiceItem {
  voice_id: string;
  name: string;
  type?: string | null;
  gender?: string | null;
  language?: string | null;
  audio_speed?: number | null;
  province?: string | null;
  is_public?: boolean | null;
  languages?: string[] | null;
  description?: string | null;
  age_group?: string | null;
  model?: string | null;
}

export interface MediaSuggestionItem {
  type: string;
  url: string;
  title?: string | null;
  description?: string | null;
  place_id?: number | null;
  place_name?: string | null;
}

export interface MediaSuggestResponse {
  query: string;
  items: MediaSuggestionItem[];
}

export interface ServiceProbeRecord {
  id: string;
  kind: "llm" | "rag" | "tts";
  label: string;
  status: "ok" | "error";
  latencyMs: number;
  detail: string;
  timestamp: string;
}
