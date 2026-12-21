enum GameType { eightBall, nineBall, snooker }

extension GameTypeInfo on GameType {
  String get id => switch (this) {
        GameType.eightBall => 'eight',
        GameType.nineBall => 'nine',
        GameType.snooker => 'snooker',
      };

  String get label => switch (this) {
        GameType.eightBall => '8-Ball',
        GameType.nineBall => '9-Ball',
        GameType.snooker => 'Snooker',
      };
}

GameType gameTypeFromId(String id) => GameType.values
    .firstWhere((t) => t.id == id, orElse: () => GameType.eightBall);
