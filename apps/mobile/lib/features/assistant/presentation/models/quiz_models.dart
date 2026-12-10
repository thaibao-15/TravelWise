/// Models and local state definitions for the TravelWise AI Play & Quiz System.
library;

enum QuizUiStage {
  idle,
  inviting,
  question,
  showingResult,
  completed,
}

enum QuizConversationPhase {
  idle,
  generatingQuestion,
  aiSpeakingQuestion,
  waitingForUser,
  userSpeaking,
  processingAnswer,
  aiResponding,
  questionCompleted;

  static QuizConversationPhase fromString(String? raw) {
    switch ((raw ?? '').trim().toUpperCase()) {
      case 'GENERATING_QUESTION':
        return QuizConversationPhase.generatingQuestion;
      case 'AI_SPEAKING_QUESTION':
        return QuizConversationPhase.aiSpeakingQuestion;
      case 'WAITING_FOR_USER':
        return QuizConversationPhase.waitingForUser;
      case 'USER_SPEAKING':
        return QuizConversationPhase.userSpeaking;
      case 'PROCESSING_ANSWER':
        return QuizConversationPhase.processingAnswer;
      case 'AI_RESPONDING':
        return QuizConversationPhase.aiResponding;
      case 'QUESTION_COMPLETED':
        return QuizConversationPhase.questionCompleted;
      case 'IDLE':
      default:
        return QuizConversationPhase.idle;
    }
  }

  String get displayLabel {
    switch (this) {
      case QuizConversationPhase.generatingQuestion:
      case QuizConversationPhase.aiSpeakingQuestion:
        return 'AI đang hỏi câu hỏi...';
      case QuizConversationPhase.waitingForUser:
        return 'Đang chờ câu trả lời của bạn — nói tự do, không cần nhấn mic';
      case QuizConversationPhase.userSpeaking:
        return 'Đang lắng nghe giọng nói của bạn...';
      case QuizConversationPhase.processingAnswer:
        return 'Đang xử lý câu trả lời của bạn...';
      case QuizConversationPhase.aiResponding:
        return 'AI đang phản hồi...';
      case QuizConversationPhase.questionCompleted:
        return 'Đang chuyển sang câu tiếp theo...';
      case QuizConversationPhase.idle:
        return 'Trả lời bằng giọng nói hoặc chạm chọn';
    }
  }
}

class QuizQuestionModel {
  final String questionId;
  final int questionNumber;
  final int totalQuestions;
  final String category;
  final String categoryName;
  final String difficulty;
  final String difficultyName;
  final String destination;
  final String questionText;
  final List<String> options;
  final String hint;
  final bool isSubjective;
  final String? correctOption;
  final String? correctAnswerText;
  final String? explanation;

  const QuizQuestionModel({
    required this.questionId,
    required this.questionNumber,
    required this.totalQuestions,
    required this.category,
    required this.categoryName,
    this.difficulty = 'EASY',
    this.difficultyName = 'Dễ',
    this.destination = 'Đà Nẵng',
    required this.questionText,
    this.options = const [],
    this.hint = '',
    this.isSubjective = false,
    this.correctOption,
    this.correctAnswerText,
    this.explanation,
  });

  factory QuizQuestionModel.fromJson(Map<String, dynamic> json) {
    final rawOpts = json['options'];
    final opts = rawOpts is List
        ? rawOpts.map((e) => e.toString()).toList()
        : const <String>[];
    return QuizQuestionModel(
      questionId: json['question_id']?.toString() ?? 'q_1',
      questionNumber: (json['question_number'] as num?)?.toInt() ?? 1,
      totalQuestions: (json['total_questions'] as num?)?.toInt() ?? 3,
      category: json['category']?.toString() ?? 'TRAVEL_QUIZ',
      categoryName: json['category_name']?.toString() ?? 'Đố Vui Du Lịch',
      difficulty: json['difficulty']?.toString() ?? 'EASY',
      difficultyName: json['difficulty_name']?.toString() ?? 'Dễ',
      destination: json['destination']?.toString() ?? 'Đà Nẵng',
      questionText: json['question_text']?.toString() ?? '',
      options: opts,
      hint: json['hint']?.toString() ?? '',
      isSubjective: json['is_subjective'] == true,
      correctOption: json['correct_option']?.toString(),
      correctAnswerText: json['correct_answer_text']?.toString(),
      explanation: json['explanation']?.toString(),
    );
  }
}

class QuizAnswerFeedback {
  final String userAnswer;
  final bool isCorrect;
  final String? correctOption;
  final String correctAnswerText;
  final int pointsEarned;
  final int bonusPoints;
  final String explanation;

  const QuizAnswerFeedback({
    required this.userAnswer,
    required this.isCorrect,
    this.correctOption,
    required this.correctAnswerText,
    required this.pointsEarned,
    this.bonusPoints = 0,
    required this.explanation,
  });

  factory QuizAnswerFeedback.fromJson(Map<String, dynamic> json) {
    return QuizAnswerFeedback(
      userAnswer: json['user_answer']?.toString() ?? '',
      isCorrect: json['is_correct'] == true,
      correctOption: json['correct_option']?.toString(),
      correctAnswerText: json['correct_answer_text']?.toString() ?? '',
      pointsEarned: (json['points_earned'] as num?)?.toInt() ?? 0,
      bonusPoints: (json['bonus_points'] as num?)?.toInt() ?? 0,
      explanation: json['explanation']?.toString() ?? '',
    );
  }
}

class QuizUiState {
  final QuizUiStage stage;
  final QuizConversationPhase conversationPhase;
  final String sessionId;
  final String category;
  final String categoryName;
  final String difficulty;
  final String destination;
  final int totalQuestions;
  final QuizQuestionModel? currentQuestion;
  final String? activeHint;
  final QuizAnswerFeedback? lastResult;
  final String? clarificationMessage;
  final bool canResume;
  final int sessionScore;
  final int totalScore;
  final int currentStreak;
  final int bestStreak;
  final int correctCount;
  final String travelerLevel;
  final String? invitationMessage;
  final String? completionMessage;

  const QuizUiState({
    this.stage = QuizUiStage.idle,
    this.conversationPhase = QuizConversationPhase.idle,
    this.sessionId = '',
    this.category = 'TRAVEL_QUIZ',
    this.categoryName = 'Đố Vui Du Lịch',
    this.difficulty = 'EASY',
    this.destination = 'Đà Nẵng',
    this.totalQuestions = 3,
    this.currentQuestion,
    this.activeHint,
    this.lastResult,
    this.clarificationMessage,
    this.canResume = false,
    this.sessionScore = 0,
    this.totalScore = 0,
    this.currentStreak = 0,
    this.bestStreak = 0,
    this.correctCount = 0,
    this.travelerLevel = 'Tân Binh Xê Dịch 🎒',
    this.invitationMessage,
    this.completionMessage,
  });

  bool get isVisible => stage != QuizUiStage.idle;

  QuizUiState copyWith({
    QuizUiStage? stage,
    QuizConversationPhase? conversationPhase,
    String? sessionId,
    String? category,
    String? categoryName,
    String? difficulty,
    String? destination,
    int? totalQuestions,
    QuizQuestionModel? currentQuestion,
    bool clearCurrentQuestion = false,
    String? activeHint,
    bool clearActiveHint = false,
    QuizAnswerFeedback? lastResult,
    bool clearLastResult = false,
    String? clarificationMessage,
    bool clearClarificationMessage = false,
    bool? canResume,
    int? sessionScore,
    int? totalScore,
    int? currentStreak,
    int? bestStreak,
    int? correctCount,
    String? travelerLevel,
    String? invitationMessage,
    String? completionMessage,
  }) {
    return QuizUiState(
      stage: stage ?? this.stage,
      conversationPhase: conversationPhase ?? this.conversationPhase,
      sessionId: sessionId ?? this.sessionId,
      category: category ?? this.category,
      categoryName: categoryName ?? this.categoryName,
      difficulty: difficulty ?? this.difficulty,
      destination: destination ?? this.destination,
      totalQuestions: totalQuestions ?? this.totalQuestions,
      currentQuestion: clearCurrentQuestion
          ? null
          : (currentQuestion ?? this.currentQuestion),
      activeHint: clearActiveHint ? null : (activeHint ?? this.activeHint),
      lastResult: clearLastResult ? null : (lastResult ?? this.lastResult),
      clarificationMessage: clearClarificationMessage
          ? null
          : (clarificationMessage ?? this.clarificationMessage),
      canResume: canResume ?? this.canResume,
      sessionScore: sessionScore ?? this.sessionScore,
      totalScore: totalScore ?? this.totalScore,
      currentStreak: currentStreak ?? this.currentStreak,
      bestStreak: bestStreak ?? this.bestStreak,
      correctCount: correctCount ?? this.correctCount,
      travelerLevel: travelerLevel ?? this.travelerLevel,
      invitationMessage: invitationMessage ?? this.invitationMessage,
      completionMessage: completionMessage ?? this.completionMessage,
    );
  }

  QuizUiState applyScoringMap(Map<String, dynamic>? scoring) {
    if (scoring == null) return this;
    return copyWith(
      totalScore: (scoring['total_score'] as num?)?.toInt() ?? totalScore,
      sessionScore: (scoring['session_score'] as num?)?.toInt() ?? sessionScore,
      currentStreak:
          (scoring['current_streak'] as num?)?.toInt() ?? currentStreak,
      bestStreak: (scoring['best_streak'] as num?)?.toInt() ?? bestStreak,
      correctCount: (scoring['correct_count'] as num?)?.toInt() ?? correctCount,
      travelerLevel: scoring['traveler_level']?.toString() ?? travelerLevel,
    );
  }
}

/// Verified offline/local question bank used when playing in text-only or local mode.
const List<QuizQuestionModel> kLocalVerifiedQuestions = [
  QuizQuestionModel(
    questionId: 'tw_dn_dragon_bridge',
    questionNumber: 1,
    totalQuestions: 3,
    category: 'TRAVEL_QUIZ',
    categoryName: 'Đố Vui Du Lịch',
    difficulty: 'EASY',
    difficultyName: 'Dễ',
    destination: 'Đà Nẵng',
    questionText:
        'Cầu Rồng ở Đà Nẵng thường phun lửa và phun nước vào lúc mấy giờ các tối cuối tuần?',
    options: [
      'A. 19 giờ tối',
      'B. 20 giờ tối',
      'C. 21 giờ tối',
      'D. 22 giờ tối',
    ],
    correctOption: 'C',
    correctAnswerText: '21 giờ tối',
    hint: 'Khung giờ rất đẹp sau bữa tối, đúng 9 giờ đêm nhé!',
    explanation:
        'Cầu Rồng Đà Nẵng phun lửa và phun nước vào đúng 21h00 các tối thứ Sáu, thứ Bảy, Chủ Nhật và các ngày lễ lớn.',
  ),
  QuizQuestionModel(
    questionId: 'tw_food_mi_quang',
    questionNumber: 2,
    totalQuestions: 3,
    category: 'FOOD_QUIZ',
    categoryName: 'Ẩm Thực Bản Địa',
    difficulty: 'EASY',
    difficultyName: 'Dễ',
    destination: 'Đà Nẵng',
    questionText:
        'Khi ăn một tô Mì Quảng chuẩn vị xứ Quảng - Đà Nẵng, thứ đồ ăn kèm giòn rụm nào hầu như không thể thiếu?',
    options: [
      'A. Quẩy nóng',
      'B. Bánh tráng nướng mè (bánh đa)',
      'C. Bánh phồng tôm',
      'D. Bánh mì bơ tỏi',
    ],
    correctOption: 'B',
    correctAnswerText: 'Bánh tráng nướng mè',
    hint: 'Một loại bánh nướng giòn có rắc thật nhiều hạt mè đen thơm phức!',
    explanation:
        'Mì Quảng chuẩn vị luôn ăn kèm rau sống tươi, đậu phộng rang và bánh tráng mè nướng bẻ nhỏ giòn rụm.',
  ),
  QuizQuestionModel(
    questionId: 'tw_guess_son_tra',
    questionNumber: 3,
    totalQuestions: 3,
    category: 'GUESS_THE_PLACE',
    categoryName: 'Đoán Địa Danh Bí Ẩn',
    difficulty: 'EASY',
    difficultyName: 'Dễ',
    destination: 'Đà Nẵng',
    questionText:
        'Đố bạn đây là nơi nào ở Đà Nẵng: Mệnh danh là "Lá phổi xanh" của thành phố, có chùa Linh Ứng với tượng Phật Bà cao 67m và loài Voọc chà vá chân nâu quý hiếm?',
    options: [
      'A. Bán đảo Sơn Trà',
      'B. Danh thắng Ngũ Hành Sơn',
      'C. Đèo Hải Vân',
      'D. Bãi biển Mỹ Khê',
    ],
    correctOption: 'A',
    correctAnswerText: 'Bán đảo Sơn Trà',
    hint: 'Bán đảo vươn mình ra biển Đông, nơi có chùa Linh Ứng Bãi Bụt và Đỉnh Bàn Cờ!',
    explanation:
        'Bán đảo Sơn Trà là khu bảo tồn thiên nhiên tuyệt đẹp của Đà Nẵng, nơi sinh sống của Voọc chà vá chân nâu.',
  ),
];
