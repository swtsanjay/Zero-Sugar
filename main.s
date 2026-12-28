// main.s
// Assembly implementation of password hashing and verification
// Target: Apple Silicon (ARM64) macOS
// Compile with: clang main.s -o password_app

.text
.globl _main

_main:
    // Standard Prologue: Save frame pointer and link register
    // Ensure 16-byte stack alignment.
    // sp is already 16-byte aligned at entry to main.
    // We subtract 16 for our frame, keeping it aligned.
    stp x29, x30, [sp, #-16]!
    mov x29, sp

    // ---------------------------------------------------------
    // Step 1: Hash the Password
    // ---------------------------------------------------------
    // Function: char *crypt(const char *key, const char *salt);
    
    // Load address of "myPassword123" from GOT into x0
    adrp x0, _password@GOTPAGE
    ldr x0, [x0, _password@GOTPAGEOFF]
    
    // Load address of salt from GOT into x1
    adrp x1, _salt@GOTPAGE
    ldr x1, [x1, _salt@GOTPAGEOFF]
    
    // Call crypt
    bl _crypt
    
    // x0 now contains the pointer to the hashed string.
    // Save it to x20 (callee-saved)
    mov x20, x0

    // Check if crypt returned NULL (error)
    cbz x20, _exit_fail

    // ---------------------------------------------------------
    // Step 2: Print "Hash: " and the Hash
    // ---------------------------------------------------------
    // Use puts to print the hash. puts adds a newline automatically.
    // Function: int puts(const char *s);
    // Argument: x0 = string
    
    // First, print a label
    adrp x0, _label_hash@GOTPAGE
    ldr x0, [x0, _label_hash@GOTPAGEOFF]
    bl _printf // Using printf for the label to avoid newline issues with puts

    // Now print the hash using puts (simpler ABI)
    mov x0, x20
    bl _puts

    // ---------------------------------------------------------
    // Step 3: Verify the Password
    // ---------------------------------------------------------
    // Call crypt again with the original password and the generated hash as salt
    
    // Load address of "myPassword123" from GOT into x0
    adrp x0, _password@GOTPAGE
    ldr x0, [x0, _password@GOTPAGEOFF]
    
    // Use the previously generated hash (in x20) as the salt
    mov x1, x20
    
    // Call crypt
    bl _crypt
    
    // ---------------------------------------------------------
    // Step 4: Compare Results
    // ---------------------------------------------------------
    // x0 is the result of the second crypt call
    // x20 is the original hash
    
    // Use strcmp to compare
    // Function: int strcmp(const char *s1, const char *s2);
    mov x0, x0  // s1
    mov x1, x20 // s2
    bl _strcmp
    
    // Check return value of strcmp
    cbz x0, _match_success  // If 0, they match

    // --- Mismatch Case ---
    adrp x0, _msg_fail@GOTPAGE
    ldr x0, [x0, _msg_fail@GOTPAGEOFF]
    bl _puts
    b _exit_prog

_match_success:
    // --- Match Case ---
    adrp x0, _msg_success@GOTPAGE
    ldr x0, [x0, _msg_success@GOTPAGEOFF]
    bl _puts

_exit_prog:
    // Exit the program with code 0
    mov x0, #0
    bl _exit

_exit_fail:
    // Exit with error code 1
    mov x0, #1
    bl _exit

// ---------------------------------------------------------
// Data Section
// ---------------------------------------------------------
.data
_password: .asciz "myPassword123"
// $6$ indicates SHA-512. 
// Note: macOS crypt might require specific salt formats.
// Let's use a simple salt without rounds for maximum compatibility.
_salt:     .asciz "$6$randomsalt" 

_label_hash: .asciz "Generated Hash: "
_msg_success: .asciz "Verification: SUCCESS\n"
_msg_fail: .asciz "Verification: FAILED\n"