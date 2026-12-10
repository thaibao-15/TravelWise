import '../providers/voice_assistant_provider.dart';

/// Rich Emotion State model representing the v1 `emotion_event` protocol.
class EmotionState {
  final String turnId;
  final int numericTurnId;
  final AvatarEmotion primary;
  final AvatarEmotion? secondary;
  final double intensity;
  final String voiceStyle;
  final String avatarExpression;
  final String avatarGesture;
  final String eyeState;
  final String eyebrowState;
  final String mouthShape;
  final String headMovement;
  final int durationMs;

  const EmotionState({
    this.turnId = 'turn_000',
    this.numericTurnId = 0,
    this.primary = AvatarEmotion.neutral,
    this.secondary,
    this.intensity = 0.7,
    this.voiceStyle = 'warm_friendly',
    this.avatarExpression = 'smile',
    this.avatarGesture = 'gentle_nod',
    this.eyeState = 'normal',
    this.eyebrowState = 'relaxed',
    this.mouthShape = 'soft_smile',
    this.headMovement = 'idle_sway',
    this.durationMs = 2400,
  });

  factory EmotionState.neutral({int numericTurnId = 0}) {
    return EmotionState(
      turnId: 'turn_${numericTurnId.toString().padLeft(3, '0')}',
      numericTurnId: numericTurnId,
      primary: AvatarEmotion.neutral,
      secondary: AvatarEmotion.calm,
      intensity: 0.4,
      voiceStyle: 'neutral',
      avatarExpression: 'neutral',
      avatarGesture: 'idle_breathing',
      eyeState: 'relaxed_blink',
      eyebrowState: 'neutral',
      mouthShape: 'relaxed',
      headMovement: 'subtle_sway',
      durationMs: 2000,
    );
  }

  EmotionState copyWith({
    String? turnId,
    int? numericTurnId,
    AvatarEmotion? primary,
    AvatarEmotion? secondary,
    double? intensity,
    String? voiceStyle,
    String? avatarExpression,
    String? avatarGesture,
    String? eyeState,
    String? eyebrowState,
    String? mouthShape,
    String? headMovement,
    int? durationMs,
  }) {
    return EmotionState(
      turnId: turnId ?? this.turnId,
      numericTurnId: numericTurnId ?? this.numericTurnId,
      primary: primary ?? this.primary,
      secondary: secondary ?? this.secondary,
      intensity: (intensity ?? this.intensity).clamp(0.0, 1.0),
      voiceStyle: voiceStyle ?? this.voiceStyle,
      avatarExpression: avatarExpression ?? this.avatarExpression,
      avatarGesture: avatarGesture ?? this.avatarGesture,
      eyeState: eyeState ?? this.eyeState,
      eyebrowState: eyebrowState ?? this.eyebrowState,
      mouthShape: mouthShape ?? this.mouthShape,
      headMovement: headMovement ?? this.headMovement,
      durationMs: durationMs ?? this.durationMs,
    );
  }
}

/// Parses standardized `emotion_event` v1 packets and legacy `emotion` packets
/// with turn-ordering validation to prevent stale events from overriding newer turns.
class EmotionEventParser {
  static int parseNumericTurnId(Object? rawTurnId, [Object? explicitNumeric]) {
    if (explicitNumeric is num) return explicitNumeric.toInt();
    if (rawTurnId is num) return rawTurnId.toInt();
    final str = rawTurnId?.toString() ?? '';
    final match = RegExp(r'(\d+)').allMatches(str);
    if (match.isNotEmpty) {
      return int.tryParse(match.last.group(1) ?? '0') ?? 0;
    }
    return 0;
  }

  /// Parses an incoming Data Channel JSON map into an [EmotionState].
  /// Returns `null` if the payload is not an emotion event or is stale (`numericTurnId < latestTurnId`).
  static EmotionState? parse(
    Map<String, dynamic> payload, {
    int latestTurnId = 0,
  }) {
    final type = payload['type']?.toString();
    if (type != 'emotion_event' && type != 'emotion') {
      return null;
    }

    final numTurn = parseNumericTurnId(
      payload['turn_id'],
      payload['numeric_turn_id'],
    );
    if (numTurn > 0 && numTurn < latestTurnId) {
      // Drop stale emotion event from an older conversational turn
      return null;
    }

    final strTurn = payload['turn_id']?.toString() ??
        'turn_${numTurn.toString().padLeft(3, '0')}';

    if (type == 'emotion_event') {
      final emMap = payload['emotion'] is Map
          ? Map<String, dynamic>.from(payload['emotion'] as Map)
          : <String, dynamic>{};
      final voiceMap = payload['voice'] is Map
          ? Map<String, dynamic>.from(payload['voice'] as Map)
          : <String, dynamic>{};
      final avatarMap = payload['avatar'] is Map
          ? Map<String, dynamic>.from(payload['avatar'] as Map)
          : <String, dynamic>{};

      final primary = AvatarEmotion.fromString(emMap['primary']?.toString());
      final rawSec = emMap['secondary']?.toString();
      final secondary =
          (rawSec != null && rawSec.isNotEmpty) ? AvatarEmotion.fromString(rawSec) : null;
      final intensity =
          ((emMap['intensity'] as num?)?.toDouble() ?? 0.8).clamp(0.0, 1.0);

      return EmotionState(
        turnId: strTurn,
        numericTurnId: numTurn,
        primary: primary,
        secondary: secondary,
        intensity: intensity,
        voiceStyle: voiceMap['style']?.toString() ?? 'warm_friendly',
        avatarExpression: avatarMap['expression']?.toString() ?? 'smile',
        avatarGesture: avatarMap['gesture']?.toString() ?? 'head_tilt',
        eyeState: avatarMap['eye_state']?.toString() ?? 'normal',
        eyebrowState: avatarMap['eyebrow_state']?.toString() ?? 'relaxed',
        mouthShape: avatarMap['mouth_shape']?.toString() ?? 'soft_smile',
        headMovement: avatarMap['head_movement']?.toString() ?? 'idle_sway',
        durationMs: (avatarMap['duration_ms'] as num?)?.toInt() ?? 2500,
      );
    }

    // Legacy `type: "emotion"` packet
    final primary = AvatarEmotion.fromString(payload['emotion']?.toString());
    final rawSec = payload['secondary_emotion']?.toString();
    final secondary =
        (rawSec != null && rawSec.isNotEmpty) ? AvatarEmotion.fromString(rawSec) : null;
    final intensity =
        ((payload['intensity'] as num?)?.toDouble() ?? 0.8).clamp(0.0, 1.0);
    final avatarMap = payload['avatar'] is Map
        ? Map<String, dynamic>.from(payload['avatar'] as Map)
        : <String, dynamic>{};

    return EmotionState(
      turnId: strTurn,
      numericTurnId: numTurn,
      primary: primary,
      secondary: secondary,
      intensity: intensity,
      voiceStyle: payload['speaking_style']?.toString() ?? 'warm_friendly',
      avatarExpression: avatarMap['expression']?.toString() ?? 'smile',
      avatarGesture: avatarMap['gesture']?.toString() ?? 'gentle_nod',
      durationMs: (avatarMap['duration_ms'] as num?)?.toInt() ?? 2400,
    );
  }
}
