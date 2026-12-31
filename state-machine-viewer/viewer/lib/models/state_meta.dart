class StateMeta {
  StateMeta({
    required this.id,
    required this.name,
    required this.isInitial,
    required this.possibleNextStates,
    this.parent,
    this.isInterface = false,
    this.interfaceTo,
    this.registered = true,
  });

  factory StateMeta.fromJson(Map<String, dynamic> json) {
    return StateMeta(
      id: '${json['id']}',
      name: '${json['name'] ?? json['id']}',
      isInitial: json['is_initial'] == true,
      possibleNextStates: [
        for (final next in (json['possible_next_states'] as List? ?? []))
          '$next',
      ],
      parent: json['parent'] as String?,
      isInterface: json['is_interface'] == true,
      interfaceTo: json['interface_to'] as String?,
    );
  }

  final String id;
  final String name;
  final bool isInitial;
  final List<String> possibleNextStates;

  /// Subsistem induk untuk kotak pengelompokan di bagan.
  final String? parent;

  /// Pintu keluar-masuk subsistem.
  final bool isInterface;

  /// Subsistem tujuan gateway keluar, kalau ada.
  final String? interfaceTo;

  /// False for IDs referenced by possible_next_states but not (yet)
  /// registered; drawn dashed so the intended flow is still visible.
  final bool registered;

  Map<String, dynamic> toJson() => {
    'id': id,
    'name': name,
    'bool': bool,
    'possibleNextStates': possibleNextStates,
    'parent':parent,
    'isInterface':isInterface,
    'registered':registered,
  };
}