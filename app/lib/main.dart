// lib/main.dart

import 'package:flutter/material.dart';
import 'package:rastreio_malotes/screens/login_screen.dart';

// --- DEFININDO AS CORES ---
const Color corPrimaria = Color(0xFF1F4E79);
const Color corDestaque = Color(0xFF2A9D8F);
const Color corClara = Colors.white;

void main() {
  runApp(const MyApp());
}

class MyApp extends StatelessWidget {
  const MyApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Rastreio de Malotes',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        primaryColor: corPrimaria,
        scaffoldBackgroundColor: corClara,

        // Define o esquema de cores principal
        colorScheme: ColorScheme.fromSeed(
          seedColor: corPrimaria,
          primary: corPrimaria,
          secondary: corDestaque,
        ),

        // Define o estilo dos botões
        elevatedButtonTheme: ElevatedButtonThemeData(
          style: ElevatedButton.styleFrom(
            backgroundColor: corPrimaria,
            foregroundColor: corClara,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(8),
            ),
          ),
        ),

        // Define a aparência dos campos de texto
        inputDecorationTheme: InputDecorationTheme(
          focusedBorder: OutlineInputBorder(
            borderSide: BorderSide(color: corDestaque, width: 2.0),
          ),
          border: OutlineInputBorder(),
        ),

        useMaterial3: true,
      ),
      home: const LoginScreen(),
    );
  }
}
