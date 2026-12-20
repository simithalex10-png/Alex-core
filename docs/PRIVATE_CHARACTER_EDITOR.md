# Editor 3D privado de personagem

## Acesso e segurança
- Abra a Administração do ALEX CORE e use **Private Studio · Editor 3D**.
- A página inicial solicita a senha administrativa em `/api/status`. O editor completo é entregue somente por `/api/private-character-editor`, que exige `X-Alex-Session` válido no servidor. A senha não é persistida no navegador e a resposta privada usa `Cache-Control: no-store`.
- A página do editor não contém chaves de IA nem endpoints de gravação no servidor. Modelos e aparência ficam no aparelho.
- Não publique modelos com direitos de terceiros sem autorização. Use personagens fictícios adultos e modelos com representação corporal não explícita.

## Importar um personagem
1. Exporte do Blender em GLB (preferencial) ou glTF.
2. Separe cada peça de roupa/acessório em uma malha própria.
3. Dê nomes descritivos às malhas. Exemplos: `Top_Blouse`, `Skirt_Long`, `Boot_Left`, `Hair_Main`, `Accessory_Earring`.
4. Importe o arquivo pelo botão **Importar modelo GLB/GLTF**.

O editor classifica nomes de malha por palavras-chave e oferece controles de visibilidade por malha, rotação/zoom de câmera, reprodução do primeiro clipe, alteração de cor/metalness/roughness e snapshots locais de aparência.

## Limitações técnicas atuais
- Não há catálogo de roupas nem modelos adicionais incluídos automaticamente. É necessário importar um GLB que contenha malhas independentes.
- Se roupa e corpo estiverem fundidos na mesma malha ou apenas pintados numa textura, não existe remoção individual confiável no navegador.
- Ocultar uma malha é uma operação real de visibilidade do Three.js, mas não substitui simulação de tecido, troca de rig ou ajuste de pesos.
- Troca de roupa entre modelos exige mesmo rig/esqueleto, pesos compatíveis e pontos de encaixe definidos. O editor inicial não faz retargeting nem fitting automático.
- Materiais PBR são editados apenas quando o material importado expõe as propriedades correspondentes.
- A lista de categorias depende dos nomes das malhas; revise a nomenclatura dos arquivos.
- Os snapshots são guardados no localStorage do navegador e são vinculados à ordem/nome das malhas do modelo. Para melhor estabilidade, mantenha nomes únicos.
- A página usa Three.js 0.170.0 por CDN; requer conexão à internet para baixar os módulos.

## Preparação profissional no Blender
- Use um rig humanoide consistente (por exemplo, estrutura compatível com VRM humanoid ou rig próprio documentado).
- Faça skinning e pesos de deformação para corpo e cada roupa.
- Mantenha cada peça como objeto/malha separado e use nomes estáveis.
- Use materiais PBR e texturas otimizadas; considere glTF Texture BasisU/KTX2 e Draco/Meshopt quando o pipeline for configurado.
- Valide o GLB no glTF Validator e teste no Safari iOS e em Android.
- Para alternar figurinos completos, exporte conjuntos compatíveis com o mesmo esqueleto e defina identificadores de slot.

## Testes
A integração está isolada numa branch de revisão e não foi publicada no Render. Os testes automatizados verificam que o HTML completo só é entregue com sessão administrativa válida. O teste de browser real (iPhone/Android) e o teste de arquivos GLB de produção ainda precisam ocorrer antes de considerar a entrega concluída.
