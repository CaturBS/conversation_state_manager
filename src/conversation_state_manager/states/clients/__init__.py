"""Client pemanggilan API eksternal untuk state.

Sengaja ditaruh di dalam package ``states``: package ``services``
yang di luar arah panggilnya menuju state (coordinator/execution
menjalankan state), jadi state tidak boleh balik mengimpor dari
sana — nanti bolak-balik dan rawan circular import. Di sini arahnya
satu: state -> states.clients -> HTTP keluar.

Satu file per API eksternal, isinya fungsi biasa yang langsung
dipanggil state, misalnya ``context_interpreter.interpret(payload)``.
Tidak ada registrasi, tidak ada suntik-menyuntik.
"""
