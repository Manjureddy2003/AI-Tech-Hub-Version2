import SectionHeader from './SectionHeader';
import { StarIcon } from './Icons';

const testimonials = [
  {
    name: 'Rahul S.',
    role: 'Data Analyst',
    quote:
      'CareerPath AI helped me understand exactly what skills I needed to land my first tech job.',
  },
  {
    name: 'Sarah J.',
    role: 'Frontend Developer',
    quote:
      'The roadmap and resume feedback made my preparation feel structured instead of overwhelming.',
  },
  {
    name: 'Amina K.',
    role: 'Product Analyst',
    quote:
      'I used the chatbot to refine my learning plan and the project guidance gave me real portfolio confidence.',
  },
];

function Testimonials() {
  return (
    <section className="py-24 sm:py-28">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <SectionHeader
          badge="Testimonials"
          title="Testimonials Section"
          description="Hear how students use CareerPath AI to build clarity, confidence, and momentum in their job search."
          center
        />

        <div className="mt-14 grid gap-6 lg:grid-cols-3">
          {testimonials.map((testimonial, index) => (
            <article
              key={testimonial.name}
              className="group rounded-[28px] border border-slate-200 bg-white p-7 shadow-lg shadow-slate-200/50 transition-all duration-300 hover:-translate-y-1 hover:border-blue-100 hover:shadow-xl hover:shadow-blue-100/60"
            >
              <div className="flex items-center gap-4">
                <div className={`flex h-14 w-14 items-center justify-center rounded-full bg-gradient-to-br text-lg font-bold text-white ${index === 0 ? 'from-blue-500 to-cyan-500' : index === 1 ? 'from-violet-500 to-fuchsia-500' : 'from-sky-500 to-blue-700'}`}>
                  {testimonial.name
                    .split(' ')
                    .map((word) => word[0])
                    .join('')}
                </div>
                <div>
                  <h3 className="text-lg font-bold text-slate-900">{testimonial.name}</h3>
                  <p className="text-sm text-slate-500">{testimonial.role}</p>
                </div>
              </div>

              <div className="mt-6 flex gap-1 text-amber-400">
                {Array.from({ length: 5 }).map((_, starIndex) => (
                  <StarIcon key={starIndex} className="h-4 w-4" />
                ))}
              </div>

              <p className="mt-5 text-base leading-7 text-slate-600">“{testimonial.quote}”</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

export default Testimonials;
