package io.github.kvsl11.autofichaope;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import android.util.Log;

import org.json.JSONArray;

import java.nio.charset.StandardCharsets;
import java.security.KeyStore;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Usuário e senha criptografados com uma chave que não sai do Android Keystore. */
final class Credenciais {
    private static final String CHAVE = "credenciais";
    private static final String CIFRA = "AES/GCM/NoPadding";
    private final SharedPreferences dados;

    Credenciais(Context contexto) {
        dados = contexto.getSharedPreferences("credenciais", Context.MODE_PRIVATE);
    }

    private static SecretKey chave() throws Exception {
        KeyStore cofre = KeyStore.getInstance("AndroidKeyStore");
        cofre.load(null);
        if (cofre.containsAlias(CHAVE)) return (SecretKey) cofre.getKey(CHAVE, null);
        KeyGenerator gerador = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        gerador.init(new KeyGenParameterSpec.Builder(CHAVE,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .build());
        return gerador.generateKey();
    }

    void salvar(String usuario, String senha) throws Exception {
        Cipher cifra = Cipher.getInstance(CIFRA);
        cifra.init(Cipher.ENCRYPT_MODE, chave());
        byte[] texto = new JSONArray().put(usuario).put(senha).toString().getBytes(StandardCharsets.UTF_8);
        dados.edit()
                .putString("texto", Base64.encodeToString(cifra.doFinal(texto), Base64.NO_WRAP))
                .putString("iv", Base64.encodeToString(cifra.getIV(), Base64.NO_WRAP))
                .apply();
    }

    /** Devolve {usuario, senha}, ou null se não houver nada salvo. */
    String[] carregar() {
        String texto = dados.getString("texto", null);
        if (texto == null) return null;
        try {
            Cipher cifra = Cipher.getInstance(CIFRA);
            byte[] iv = Base64.decode(dados.getString("iv", ""), Base64.NO_WRAP);
            cifra.init(Cipher.DECRYPT_MODE, chave(), new GCMParameterSpec(128, iv));
            JSONArray par = new JSONArray(new String(
                    cifra.doFinal(Base64.decode(texto, Base64.NO_WRAP)), StandardCharsets.UTF_8));
            return new String[]{par.getString(0), par.getString(1)};
        } catch (Exception erro) {
            Log.w("AutoFicha", "Credenciais ilegíveis; será preciso digitar de novo", erro);
            return null;
        }
    }

    void remover() {
        dados.edit().clear().apply();
    }
}
