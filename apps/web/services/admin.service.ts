import { apiFetch } from "@/services/api";
import { API_BASE_URL } from "@/lib/constants";
import type {
  AdminCategory,
  AdminCategoryCreate,
  AdminConversation,
  AdminItineraryDetail,
  AdminKnowledgeArticle,
  AdminKnowledgeCreate,
  AdminMessage,
  AdminPlace,
  AdminPlaceCreate,
  AdminPlaceImage,
  AdminPlaceImageCreate,
  AdminReview,
  AdminReviewListResponse,
  AdminTripListResponse,
  AdminTripSummary,
  AdminTripUpdate,
  AdminUser,
  AdminUserUpdate,
  BlazeVoiceItem,
  LiveKitStatus,
  LLMTestResponse,
  MediaSuggestionItem,
  RAGSearchResponse,
  STTStatus,
  TTSStatus,
} from "@/types/admin";

export function resolveAdminImageUrl(url?: string | null): string | null {
  if (!url) return null;
  const trimmed = url.trim();
  if (!trimmed) return null;
  if (trimmed.startsWith("/")) {
    return `${API_BASE_URL}${trimmed}`;
  }
  if (
    trimmed.includes("wikimedia.org") ||
    trimmed.includes("wikipedia.org") ||
    trimmed.includes("openstreetmap.org")
  ) {
    return `${API_BASE_URL}/api/v1/media/image-proxy?url=${encodeURIComponent(trimmed)}`;
  }
  return trimmed;
}

export function formatAdminDate(value?: string | null): string {
  if (!value) return "Chưa có";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
}

export function formatAdminDateTime(value?: string | null): string {
  if (!value) return "Chưa có";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatVnd(amount?: number | null): string {
  if (amount == null || Number.isNaN(amount)) return "Chưa ước tính";
  return new Intl.NumberFormat("vi-VN", {
    style: "currency",
    currency: "VND",
    maximumFractionDigits: 0,
  }).format(amount);
}

export const adminService = {
  // ── Users ───────────────────────────────────────────────────────────────────
  async listUsers(): Promise<AdminUser[]> {
    return apiFetch<AdminUser[]>("/api/v1/users/");
  },

  async getUser(userId: number): Promise<AdminUser> {
    return apiFetch<AdminUser>(`/api/v1/users/${userId}`);
  },

  async updateUser(userId: number, payload: AdminUserUpdate): Promise<AdminUser> {
    return apiFetch<AdminUser>(`/api/v1/users/${userId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  async deleteUser(userId: number): Promise<void> {
    return apiFetch<void>(`/api/v1/users/${userId}`, {
      method: "DELETE",
    });
  },

  // ── Categories ──────────────────────────────────────────────────────────────
  async listCategories(): Promise<AdminCategory[]> {
    return apiFetch<AdminCategory[]>("/api/v1/categories/");
  },

  async createCategory(payload: AdminCategoryCreate): Promise<AdminCategory> {
    return apiFetch<AdminCategory>("/api/v1/categories/", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  // ── Destinations / Places ───────────────────────────────────────────────────
  async listPlaces(
    categoryId?: number | null,
    skip = 0,
    limit = 200
  ): Promise<AdminPlace[]> {
    const params = new URLSearchParams({
      skip: String(skip),
      limit: String(limit),
    });
    if (categoryId != null && categoryId > 0) {
      params.set("category_id", String(categoryId));
    }
    return apiFetch<AdminPlace[]>(`/api/v1/places/?${params.toString()}`);
  },

  async searchPlaces(query: string, skip = 0, limit = 50): Promise<AdminPlace[]> {
    const params = new URLSearchParams({
      q: query,
      skip: String(skip),
      limit: String(limit),
    });
    return apiFetch<AdminPlace[]>(`/api/v1/places/search?${params.toString()}`);
  },

  async getPlace(placeId: number): Promise<AdminPlace> {
    return apiFetch<AdminPlace>(`/api/v1/places/${placeId}`);
  },

  async createPlace(payload: AdminPlaceCreate): Promise<AdminPlace> {
    return apiFetch<AdminPlace>("/api/v1/places/", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async getPlaceImages(placeId: number): Promise<AdminPlaceImage[]> {
    return apiFetch<AdminPlaceImage[]>(`/api/v1/places/${placeId}/images`);
  },

  async addPlaceImage(
    placeId: number,
    payload: AdminPlaceImageCreate
  ): Promise<AdminPlaceImage> {
    return apiFetch<AdminPlaceImage>(`/api/v1/places/${placeId}/images`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async getPlaceKnowledge(placeId: number): Promise<AdminKnowledgeArticle[]> {
    return apiFetch<AdminKnowledgeArticle[]>(`/api/v1/places/${placeId}/knowledge`);
  },

  async createPlaceKnowledge(
    placeId: number,
    payload: AdminKnowledgeCreate
  ): Promise<AdminKnowledgeArticle> {
    return apiFetch<AdminKnowledgeArticle>(`/api/v1/places/${placeId}/knowledge`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async suggestMedia(query: string): Promise<MediaSuggestionItem[]> {
    const params = new URLSearchParams({ q: query });
    return apiFetch<MediaSuggestionItem[]>(
      `/api/v1/media/suggest?${params.toString()}`
    );
  },

  // ── Trips & Itineraries ─────────────────────────────────────────────────────
  async listTrips(
    skip = 0,
    limit = 50,
    statusFilter?: string
  ): Promise<AdminTripListResponse> {
    const params = new URLSearchParams({
      skip: String(skip),
      limit: String(limit),
    });
    if (statusFilter && statusFilter !== "ALL") {
      params.set("status", statusFilter);
    }
    return apiFetch<AdminTripListResponse>(`/api/v1/trips?${params.toString()}`);
  },

  async getTrip(tripId: number): Promise<AdminTripSummary> {
    return apiFetch<AdminTripSummary>(`/api/v1/trips/${tripId}`);
  },

  async getTripItinerary(tripId: number): Promise<AdminItineraryDetail> {
    return apiFetch<AdminItineraryDetail>(`/api/v1/trips/${tripId}/itinerary`);
  },

  async updateTrip(
    tripId: number,
    payload: AdminTripUpdate
  ): Promise<AdminTripSummary> {
    return apiFetch<AdminTripSummary>(`/api/v1/trips/${tripId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  async deleteTrip(tripId: number): Promise<void> {
    return apiFetch<void>(`/api/v1/trips/${tripId}`, {
      method: "DELETE",
    });
  },

  // ── Reviews ─────────────────────────────────────────────────────────────────
  async listPlaceReviews(
    placeId: number,
    options: {
      skip?: number;
      limit?: number;
      rating?: number | null;
      sortBy?: "newest" | "helpful" | "rating_high" | "rating_low";
    } = {}
  ): Promise<AdminReviewListResponse> {
    const params = new URLSearchParams({
      skip: String(options.skip ?? 0),
      limit: String(options.limit ?? 50),
      sort_by: options.sortBy ?? "newest",
    });
    if (options.rating != null && options.rating >= 1 && options.rating <= 5) {
      params.set("rating", String(options.rating));
    }
    return apiFetch<AdminReviewListResponse>(
      `/api/v1/places/${placeId}/reviews?${params.toString()}`
    );
  },

  async replyReview(reviewId: number, ownerReply: string): Promise<AdminReview> {
    return apiFetch<AdminReview>(`/api/v1/reviews/${reviewId}/reply`, {
      method: "POST",
      body: JSON.stringify({ owner_reply: ownerReply }),
    });
  },

  async deleteReview(reviewId: number): Promise<void> {
    await apiFetch<unknown>(`/api/v1/reviews/${reviewId}`, {
      method: "DELETE",
    });
  },

  // ── Conversations ───────────────────────────────────────────────────────────
  async listConversations(skip = 0, limit = 50): Promise<AdminConversation[]> {
    const params = new URLSearchParams({
      skip: String(skip),
      limit: String(limit),
    });
    return apiFetch<AdminConversation[]>(
      `/api/v1/conversations/?${params.toString()}`
    );
  },

  async getConversationMessages(conversationId: number): Promise<AdminMessage[]> {
    return apiFetch<AdminMessage[]>(
      `/api/v1/conversations/${conversationId}/messages`
    );
  },

  async deleteConversation(conversationId: number): Promise<void> {
    return apiFetch<void>(`/api/v1/conversations/${conversationId}`, {
      method: "DELETE",
    });
  },

  // ── AI / RAG ────────────────────────────────────────────────────────────────
  async testLLM(
    prompt: string
  ): Promise<{ data: LLMTestResponse; latencyMs: number }> {
    const started = performance.now();
    const data = await apiFetch<LLMTestResponse>("/api/v1/rag/test-llm", {
      method: "POST",
      body: JSON.stringify({ prompt }),
    });
    const latencyMs = Math.round(performance.now() - started);
    return { data, latencyMs };
  },

  async searchRAG(
    query: string,
    topK = 5
  ): Promise<{ data: RAGSearchResponse; latencyMs: number }> {
    const started = performance.now();
    const data = await apiFetch<RAGSearchResponse>("/api/v1/rag/search", {
      method: "POST",
      body: JSON.stringify({ query, top_k: topK }),
    });
    const latencyMs = Math.round(performance.now() - started);
    return { data, latencyMs };
  },

  // ── Voice AI (LiveKit / Blaze TTS / Blaze STT) ──────────────────────────────
  async getLiveKitStatus(): Promise<LiveKitStatus> {
    return apiFetch<LiveKitStatus>("/api/v1/livekit/status");
  },

  async getTTSStatus(): Promise<TTSStatus> {
    return apiFetch<TTSStatus>("/api/v1/tts/status");
  },

  async getSTTStatus(): Promise<STTStatus> {
    return apiFetch<STTStatus>("/api/v1/stt/status");
  },

  async listTTSVoices(filters?: {
    language?: string;
    gender?: string;
    province?: string;
    refresh?: boolean;
  }): Promise<BlazeVoiceItem[]> {
    const params = new URLSearchParams();
    if (filters?.language) params.set("language", filters.language);
    if (filters?.gender) params.set("gender", filters.gender);
    if (filters?.province) params.set("province", filters.province);
    if (filters?.refresh) params.set("refresh", "true");
    const qs = params.toString();
    return apiFetch<BlazeVoiceItem[]>(
      `/api/v1/tts/voices${qs ? `?${qs}` : ""}`
    );
  },

  async synthesizeVoicePreview(payload: {
    text: string;
    speaker_id?: string;
    speed?: string;
  }): Promise<{ blobUrl: string; latencyMs: number }> {
    const started = performance.now();
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
    };
    if (typeof window !== "undefined") {
      try {
        const token =
          localStorage.getItem("travelwise_token") ||
          localStorage.getItem("token");
        if (token) {
          headers["Authorization"] = `Bearer ${token}`;
        }
      } catch {
        // Ignore storage errors
      }
    }
    const response = await fetch(`${API_BASE_URL}/api/v1/tts`, {
      method: "POST",
      headers,
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      let detail = `Không thể tổng hợp giọng đọc (HTTP ${response.status})`;
      try {
        const errBody = await response.json();
        if (typeof errBody?.detail === "string") {
          detail = errBody.detail;
        }
      } catch {
        // Ignore parse failure
      }
      throw new Error(detail);
    }

    const blob = await response.blob();
    const latencyMs = Math.round(performance.now() - started);
    const blobUrl = URL.createObjectURL(blob);
    return { blobUrl, latencyMs };
  },
};
